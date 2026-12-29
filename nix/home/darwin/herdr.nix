# The herdr binary is installed in modules/darwin/homebrew.nix.
{ ... }:
{
	home.file.".config/herdr/config.toml".source = ../../files/herdr.toml;
}
