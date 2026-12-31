# Hermes Agent

The self-improving AI agent by [Nous Research](https://github.com/NousResearch/hermes-agent), packaged for Runtipi with its native dashboard.

**Wizard build (v0.23.3-wizard5).** The official `nousresearch/hermes-agent:v0.23.3` image, pinned by digest, with these add-ons and nothing else changed:

- **Claude Code 2.1.296**, Anthropic's official CLI (integrity-checked, auto-update off).
- **Claude Subscription DirectSDK (Experimental)**, NousResearch's official provider plugin (MIT, version 0.3.3 from humanitylabs-org/hermes-official-plugins, a plain copy of NousResearch/hermes-official-plugins, pinned commit `e8fd182`, with Claude Code telemetry off), built into Hermes' provider folder.
- **Holographic memory 0.30.0**, the local fact-store memory provider that moved out of Hermes core into a catalog plugin (MIT, itpartypattaya/hermes-plugin-holographic at commit `ed73195`, the commit Hermes' own catalog pins), built in where it lived in core. Agents that use it start with their memory working, also without internet, and nothing is downloaded at first start.

Together they let Hermes use the Claude subscription you connect in the **Claude app**. Your current model and provider stay exactly as they are until you choose Claude yourself.

## First use

Choose a dashboard username and strong password during installation. Open the app, sign in with those credentials, and configure your AI provider using Hermes's own setup interface. Model access may require a separate subscription or API key; none is included.

## Use your Claude subscription (optional)

1. Install the **Claude app**, press **Connect**, sign in and paste the code. Press **Test** to check it. Approve Hermes Agent's **Claude sign-in** share grant in App Manager.
2. In Hermes, open the model picker (or run `hermes model` in the app's terminal) and choose **Claude Subscription DirectSDK (Experimental)**, then **Opus**.

Hermes runs the official Claude Code for each request. The Claude app owns the config folder in its app-data and exports the `claude-login` share; Hermes Agent's `wizard.md` declares `mounts: [{app: wizard-claude, share: claude-login, path: /claude}]`. App Manager adds that bind mount only while the share grant exists; revocation removes it on restart. Sharing the whole folder preserves Claude Code's refresh lock. Hermes core never reads that sign-in. If you pick Claude before connecting or granting the share, Claude Code has no usable login: connect in the Claude app and grant access, then try again. This is for your own subscription on your own server; products for other people should use API keys.

This legacy store entry requires the App Manager implementation of Wizard OS decisions #79/#80. Stock Runtipi does not compile `mounts:`. Upgrade/migrate the Claude provider before starting Hermes; the old AI Accounts app is deprecated and must not keep refreshing a copied login.

## Private access

Use a trusted LAN or VPN such as Tailscale. Public domain exposure is disabled in this recipe. That setting does **not** firewall the app's published port: on a public VPS, restrict inbound access at the host/provider firewall and verify the port is unreachable from the public internet. Prefer your private HTTPS URL. Anyone with dashboard access can operate this Hermes instance.

## Data and permissions

All Hermes state is persisted in this app's `data` directory, mounted at `/opt/data`. Updating to the Wizard build does not touch it. Back up that directory before upgrades. There is no Docker socket, privileged mode, host networking, or access to the host's existing Hermes installation. This is a normal agent, not a server caretaker.

The official image starts its initialization as root and then runs Hermes as UID/GID 1000 (matching the Claude app, so official Claude Code processes can coordinate refresh in the granted folder). Do not override the container user or entrypoint. Provider credentials, plugins, skills, and configuration remain managed by upstream Hermes.

## Updates

Use Runtipi app updates to update the pinned image; do not modify the image in place. Back up app data before updating; reverting an image alone may not undo a data migration.
