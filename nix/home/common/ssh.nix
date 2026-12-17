{ config, ... }:
{
	programs.ssh = {
		enable = true;
		enableDefaultConfig = false;
		# Machine-local hosts (not committed) go in ~/.ssh/config.local;
		# ssh skips the Include when the file is missing.
		includes = [ "~/.ssh/config.local" ];
		settings."github.com" = {
			IdentityFile = config.my.githubSshKey;
			IdentitiesOnly = true;
			AddKeysToAgent = "yes";
			# UseKeychain is Apple-only; IgnoreUnknown keeps Linux OpenSSH
			# from rejecting the config.
			IgnoreUnknown = "UseKeychain";
			UseKeychain = true;
		};
	};
}
