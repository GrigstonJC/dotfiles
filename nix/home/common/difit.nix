# difit — local web viewer for git diffs (https://github.com/yoshiko-pg/difit).
# Not in nixpkgs, so `difit` is a thin npx wrapper over nix's nodejs. The npm
# version it runs is read from the `difit` flake input's package.json, and the
# same input supplies its Claude Code skills — `nix flake update` bumps both
# together. See CLAUDE.md.
{ pkgs, difitSrc, ... }:
let
	version = (builtins.fromJSON (builtins.readFile "${difitSrc}/package.json")).version;
	# Copy just one skill dir into the store, so the closure doesn't carry the
	# whole difit repo (~12 MiB) along with it.
	skill = name: builtins.path { path = "${difitSrc}/skills/${name}"; name = "difit-skill-${name}"; };
in
{
	home.packages = [
		(pkgs.writeShellScriptBin "difit" ''
			exec ${pkgs.nodejs}/bin/npx -y difit@${version} "$@"
		'')
	];

	home.file.".claude/skills/difit".source = skill "difit";
	home.file.".claude/skills/difit-review".source = skill "difit-review";
}
