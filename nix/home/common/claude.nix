# Claude Code's personal configuration. Its content lives in a private
# repository cloned to ~/.config/claude-private; this module only links
# ~/.claude to that clone, out of the store, so edits take effect without
# a rebuild. See CLAUDE.md.
{ config, ... }:
let
	clone = "${config.home.homeDirectory}/.config/claude-private";
	link = path: config.lib.file.mkOutOfStoreSymlink "${clone}/${path}";
in
{
	home.file.".claude/CLAUDE.md".source = link "CLAUDE.md";
	home.file.".claude/rules".source = link "rules";
	home.file.".claude/references".source = link "references";
	home.file.".claude/employers".source = link "employers";
	home.file.".claude/hooks/employer-rules.sh".source = link "hooks/employer-rules.sh";
}
