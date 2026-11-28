# Remove unused option-sensitive shell precheck

Before Python lookup, resolve-wikilink.sh computed an unused basename and an unused normalized string. basename interpreted option-looking note targets such as -n, -e and -- as options, failing before the actual literal resolver ran. Removing the two unused assignments lets the existing Python lookup handle these names. Python already computes its own normalized title value. No lookup ranking, containment, alias, ambiguity, scan or race policy changes.

The validator's separate literal diagnostic repair does not correct this lookup fault. Existing dash-named notes were falsely reported broken, even after its output write was fixed. This repair is separately qualified.
