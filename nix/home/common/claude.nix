# Claude Code's personal configuration. Its content lives in a private
# repository cloned to ~/.config/claude-private; this module only links
# ~/.claude to that clone, out of the store, so edits take effect without
# a rebuild, and merges the clone's shared settings into
# ~/.claude/settings.json on each switch. The `claude-sync` command pulls
# the clone and merges the settings between switches; Claude Code's session
# start hook runs it, and with my.claudeSync.background a background job runs
# it every 5 minutes. See CLAUDE.md.
{ config, lib, pkgs, ... }:
let
	clone = "${config.home.homeDirectory}/.config/claude-private";
	settingsFile = "${config.home.homeDirectory}/.claude/settings.json";
	link = path: config.lib.file.mkOutOfStoreSymlink "${clone}/${path}";
	mergeCommand = ''${pkgs.python3}/bin/python3 ${../../files/claude_settings_merge.py} "${clone}" "${settingsFile}"'';

	# A failure prints a dated line and the sync carries on, so a GitHub outage
	# leaves the clone as it was until a later run succeeds. The low-speed
	# limit ends a pull that GitHub accepts but stalls, which would otherwise
	# block later runs.
	claudeSync = pkgs.writeShellScriptBin "claude-sync" ''
		timestamp() { ${pkgs.coreutils}/bin/date '+%Y-%m-%d %H:%M:%S'; }
		if [ ! -d "${clone}/.git" ]; then
			echo "$(timestamp) ${clone} is not a git clone; nothing to sync"
			exit 0
		fi
		${pkgs.git}/bin/git -C "${clone}" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 \
			pull --ff-only --quiet 2>&1 \
			|| echo "$(timestamp) pull failed; merging the settings already in the clone"
		${mergeCommand} 2>&1 || echo "$(timestamp) settings merge failed; settings.json is unchanged"
	'';
in
{
	home.packages = [ claudeSync ];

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

	launchd.agents.claude-private-sync = lib.mkIf (pkgs.stdenv.hostPlatform.isDarwin && config.my.claudeSync.background) {
		enable = true;
		config = {
			ProgramArguments = [ "${claudeSync}/bin/claude-sync" ];
			RunAtLoad = true;
			StartInterval = 300;
			StandardOutPath = "${config.home.homeDirectory}/Library/Logs/claude-private-sync.log";
			StandardErrorPath = "${config.home.homeDirectory}/Library/Logs/claude-private-sync.log";
		};
	};

	systemd.user = lib.mkIf (pkgs.stdenv.hostPlatform.isLinux && config.my.claudeSync.background) {
		services.claude-private-sync = {
			Unit.Description = "Pull the claude-private clone and merge its shared Claude settings";
			Service = {
				Type = "oneshot";
				ExecStart = "${claudeSync}/bin/claude-sync";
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
