# Claude Code's personal configuration. Its content lives in a private
# repository cloned to ~/.config/claude-private; this module only links
# ~/.claude to that clone, out of the store, so edits take effect without
# a rebuild, and merges the clone's shared settings into
# ~/.claude/settings.json on each switch. See CLAUDE.md.
{ config, lib, pkgs, ... }:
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
	home.file.".claude/statusline-command.sh".source = link "statusline-command.sh";

	# A failed merge prints a message and doesn't stop the rest of activation.
	home.activation.claudeSettings = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
		run ${pkgs.python3}/bin/python3 ${../../files/claude_settings_merge.py} \
			"${clone}" "${config.home.homeDirectory}/.claude/settings.json" \
			|| echo "Claude settings merge failed; settings.json is unchanged" >&2
	'';
}
