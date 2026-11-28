# Root comments within verification replacement

An unindented YAML comment inside the root verified sequence previously ended the skipped block. Old entries below it survived a successful restamp. Root-column comment lines now remain in the output while replacement continues across them, so comments are not deleted and stale entries are replaced as for an adjacent sequence.

A following noncomment root field still ends the block. Comment lines can move relative to the inserted replacement entry, since all new verification metadata is inserted at the original verified key. This is not a general YAML parser; unusual indentation, duplicate root keys and existing frontmatter normalization limitations remain. Blank separator removal from the earlier repair also remains. Body/newline, in-place IO/crash, race, link and path policies are unchanged.
