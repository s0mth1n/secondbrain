"""Conservative semantic YAML for mutation plans, never a lossy reserializer."""
import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


class UnsupportedYAML(ValueError):
    pass


def parse_mapping(text):
    # Aliases, anchors and merge keys need semantic expansion. Refuse instead
    # of guessing which textual occurrence a targeted change should edit.
    try:
        if any(isinstance(token, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken))
               for token in yaml.scan(text)):
            raise UnsupportedYAML('YAML anchors and aliases are not supported for repair')
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        raise UnsupportedYAML('Malformed YAML metadata') from None
    # An empty/comment-only metadata block has no YAML node. Explicit null,
    # ~, document markers and other scalar content are not empty metadata.
    if node is None and all(not line.strip() or line.lstrip().startswith('#')
                            for line in text.splitlines()):
        return {}, MappingNode('tag:yaml.org,2002:map', [])
    if not isinstance(node, MappingNode) or not isinstance(data, dict):
        raise UnsupportedYAML('Metadata must be a YAML mapping')

    def check(current):
        if isinstance(current, MappingNode):
            keys = set()
            for key, value in current.value:
                if not isinstance(key, ScalarNode) or key.tag != 'tag:yaml.org,2002:str':
                    raise UnsupportedYAML('Metadata keys must be strings')
                if key.value in keys or key.value == '<<':
                    raise UnsupportedYAML('Duplicate or merged YAML keys are not supported')
                keys.add(key.value)
                check(value)
        elif isinstance(current, SequenceNode):
            for child in current.value:
                check(child)
    check(node)
    return data, node


def edge_targets(lines):
    """Return exact scalar character ranges and decoded target strings.

    Only actual top-level links entries can change. Nested examples and block
    scalars that merely contain target-looking text are never candidates.
    """
    text = '\n'.join(lines)
    data, root = parse_mapping(text)
    links = next((value for key, value in root.value if key.value == 'links'), None)
    if links is None:
        return []
    if not isinstance(links, SequenceNode):
        raise UnsupportedYAML('links must be a YAML sequence')
    out = []
    for item in links.value:
        if not isinstance(item, MappingNode) or item.flow_style:
            raise UnsupportedYAML('Each link must be a block mapping')
        target = next((value for key, value in item.value if key.value == 'target'), None)
        if (not isinstance(target, ScalarNode) or target.tag != 'tag:yaml.org,2002:str'
                or not target.value.strip() or target.style in ('|', '>')
                or target.start_mark.line != target.end_mark.line):
            raise UnsupportedYAML('Each link needs a nonempty single-line string target')
        out.append((target.start_mark.index, target.end_mark.index, target.value))
    return out
