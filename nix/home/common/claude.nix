# Claude Code's personal configuration. Its content lives in a private
# repository cloned to ~/.config/claude-private; this module only links
# ~/.claude to that clone, out of the store, so edits take effect without
# a rebuild, and merges the clone's shared settings into
# ~/.claude/settings.json on each switch. A background job also pulls the
# clone and merges the settings every 5 minutes, so changes pushed from
# another machine arrive without a switch. See CLAUDE.md.
{ config, lib, pkgs, ... }:
let
	clone = "${config.home.homeDirectory}/.config/claude-private";
	settingsFile = "${config.home.homeDirectory}/.claude/settings.json";
	link = path: config.lib.file.mkOutOfStoreSymlink "${clone}/${path}";
	mergeCommand = ''${pkgs.python3}/bin/python3 ${../../files/claude_settings_merge.py} "${clone}" "${settingsFile}"'';

	# Each failure prints one dated line and the job carries on, so a GitHub
	# outage leaves the clone as it was until a later run succeeds.
	syncScript = pkgs.writeShellScript "claude-private-sync" ''
		timestamp() { ${pkgs.coreutils}/bin/date '+%Y-%m-%d %H:%M:%S'; }
		if [ ! -d "${clone}/.git" ]; then
			echo "$(timestamp) ${clone} is not a git clone; nothing to sync"
			exit 0
		fi
		${pkgs.git}/bin/git -C "${clone}" pull --ff-only --quiet 2>&1 \
			|| echo "$(timestamp) pull failed; merging the settings already in the clone"
		${mergeCommand} 2>&1 || echo "$(timestamp) settings merge failed; settings.json is unchanged"
	'';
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
		run ${mergeCommand} \
			|| echo "Claude settings merge failed; settings.json is unchanged" >&2
	'';

	launchd.agents.claude-private-sync = lib.mkIf pkgs.stdenv.isDarwin {
		enable = true;
		config = {
			ProgramArguments = [ "${syncScript}" ];
			RunAtLoad = true;
			StartInterval = 300;
			StandardOutPath = "${config.home.homeDirectory}/Library/Logs/claude-private-sync.log";
			StandardErrorPath = "${config.home.homeDirectory}/Library/Logs/claude-private-sync.log";
		};
	};

	systemd.user = lib.mkIf pkgs.stdenv.isLinux {
		services.claude-private-sync = {
			Unit.Description = "Pull the claude-private clone and merge its shared Claude settings";
			Service = {
				Type = "oneshot";
				ExecStart = "${syncScript}";
			};
		};
		timers.claude-private-sync = {
			Unit.Description = "Sync the claude-private clone every 5 minutes";
			Timer = {
				OnStartupSec = "1min";
				OnUnitActiveSec = "5min";
			};
			Install.WantedBy = [ "timers.target" ];
		};
	};
}
