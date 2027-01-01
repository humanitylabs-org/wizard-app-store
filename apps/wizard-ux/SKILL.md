---
name: wizard-interface
description: "Where is, what is, how to: any Wizard setting or screen. Use when the owner asks what something in Wizard is, where a setting or screen is, or how to do something in Wizard on the phone or computer (Settings, Try new features switches, updates, Chats, Home, apps, voice). Load it before wizard-guide for these."
---

# Wizard interface manual

Every screen, Settings page and feature switch of the Wizard interface (the phone app and the desktop in a browser or the Mac app), with where it is and what it does. Written from the interface code of this Wizard's release.

- Give the exact path the way it reads on screen, e.g. Settings › About & updates › Updates › Automatic, and how to open Settings (Open Settings, below).
- Say the condition when there is one (For testers channel only, Android app only, desktop only, only when the box has it).
- You can't flip these switches or settings for the owner: they are owner-only, on the owner's screen. Tell them what to tap.
- Never invent a setting, page or button. If what they ask for isn't in this manual, say it isn't in the Wizard interface as far as you know, and ask for a screenshot of where they are looking. Don't search your own files for interface text: the interface code isn't in your container.
- Names in Wizard: the agent is 'Wizard' (or the name the owner gave it); 'WizardOS' is the server software; the interface on phone and desktop is just 'Wizard'.

## Screens

- **Home**: The start screen: Working, Ready, Resources bars, your apps. Desktop: AI apps view: close the open chat (✕, Esc or ⌥`) for the empty Home: message box, orb, pinned apps; Desks view: the house, top left (⌥`). Phone: Home in the bottom bar. Hold the Messenger tile to pin another app; swipe the Apps tile sideways for your last two apps.
- **Chats**: Agent chats: Inbox, Sent, Archived; Search, Filter (sorts too). + New chat. Hold or right-click a chat: Pin, Rename, Mark unread, Snooze, Archive/Restore. Desktop: AI apps view: chats sidebar on the left (search ⌥K, + New chat ⌥N); Desks view: the Inbox count in the top bar (⌥I). Phone: Chats in the bottom bar, or hold the orb and say 'chats'.
- **Work**: Chats opened at a section (a link to Working, Ready, Archive …).
- **Chats › Errors**: Chats whose last reply failed, with Retry (and why, with Why a reply failed on).
- **Chats › Working**: Chats where the agent is still working; order set in Settings › Chats & app screens › Working threads.
- **Chats › Saved**: Messages you sent while Wizard was restarting its Agent Service; they are kept and send by themselves after the restart.
- **Chats › Ready**: Chats with a reply for you (needs you and unread first); its order bar offers Priority, Newest, Oldest, By subject.
- **Chats › Yesterday**: Ready chats from yesterday (By day layout).
- **Chats › Past week**: Ready chats from the past week (By day layout).
- **Chats › Snoozed**: Chats you snoozed (row menu › Snooze, pick when); they come back to Ready at that time, or Restore now.
- **Chats › Archive**: Chats you archived (or done notifications); Restore brings one back. Archive is always the last section.
- **Chats › Drafts**: An older link name; it opens Chats (unsent words stay in each chat's own box).
- **Apps**: Every installed app, with search; each opens on its own desk (desktop AI apps view: a panel beside the chat). Desktop: AI apps view: the Apps column on the right (pinned apps, then open ones; + Add an app lists the rest; Tidy closes apps unused for 24 h); any view: search (⌥Space). Phone: swipe the orb up.
- **App Store**: Get new apps for this Wizard: each app's page with Get / Open. Desktop: Apps column › + Add an app › Get more, or search 'App Store' (⌥Space). Phone: apps menu › View all apps › App Store: a panel.
- **App Store install link**: A link that opens one app's page in the App Store to install it; an app your agent built opens an Install sheet.
- **Agents**: The Agents app: your agents (main and others), each with its own chats, look and what it may use.
- **Files**: The Files app: your Wizard's files and folders (on a Mac, the shared Wizard folder).
- **Settings**: See Settings below. Desktop: the cog at the bottom left under the chats list (AI apps view); the gear in the top bar (Desks view, ⌥,). Phone: the gear at the top right of Home.
- **Settings › Appearance**: A link straight to the skin picker.
- **Settings › Resources**: A link straight to the Resources (AI usage) page.
- **Gestures & help**: Phone: tap the orb to talk, hold it for a command, swipe it up for apps, down to hide the bars, sideways between desks; Practice again. Desktop: hold ⌥ to see the keys. Desktop: Settings › About & updates › Gestures & help, or ⌥/. Phone: Settings › About & updates › Gestures & help, or say 'help'.
- **Practice tour**: The first-run practice of the orb gestures; start it again from Gestures & help › Practice again.
- **AI apps view (desktop)**: Left: chats sidebar (Wizard switcher, search ⌥K, ◫ folds it ⌥L, Settings cog, + New chat). Middle: open chat, message box, model, orb. Right: Apps column (pinned, open, + Add an app, Tidy). ⌥1–⌥0 pick an app, ⌥W closes, ⌥R folds the column, ⌥H hides both sides.
- **Apps view**: Every open app has its own full-screen window, with a + sheet listing Open, Installed and Get more apps.
- **Orb view**: A view where your apps float as satellites around the orb (phone Home and a desktop scene).
- **Desktop top bar (Desks view)**: Left: Home and your desks (+ New desktop). Right: search (⌥Space, also ⌘K), Talk about this (⌥S), Tell the computer (⌥C), Dictate (⌥D), New voice chat (⌥V), the Inbox count (⌥I, opens Chats), Settings (⌥,), Keys guide (⌥/). The AI apps view has no top bar.
- **Desks (phone) / desktops**: Spaces for apps and chats. Phone: swipe the orb sideways or tap the dots under it (long-press: all). Desktop (Desks view): the desks in the top bar, + New desktop; ⌥` or ⌥1 Home, ⌥2–⌥9 the next desks.
- **Phone orb**: Tap: talk to Wizard (tap again to send). Hold: a command for the phone ('calendar', 'next desk', 'settings'). Swipe up: apps; down: hide the bars; sideways: desks. While recording: Cancel, Pause, Screenshot, Attach.
- **Spaces**: Named chat groups you make (a chat can be in several); pick one in Chats' Focus strip. Ask the agent to make or fill a Space. Spaces are the channels (Chats › Tags tab at the bottom).
- **Snooze and Archive**: From a chat's menu (long-press or right-click): Snooze hides it until a time you pick (Chats › Snoozed); Archive files it (Chats › Archive); Restore brings it back. One-tap Snooze parks it at Ready's bottom.
- **Update card**: At the top of Settings (and a pop-up on Home): Interface updated · Reload, or WizardOS update · Install / Install now, or Updating WizardOS… with progress.
- **My skin**: Your own skin, made with + New skin in Settings › Appearance › Skins; ask the agent to change it ('make my chat text a little bigger').

## Settings

Open Settings: desktop, the cog at the bottom left under the chats list (Desks view: the top-bar gear, ⌥,); phone, the gear at the top right of Home, or hold the orb and say 'settings'. Phone and desktop show the same pages; empty ones hide.
Search settings: the box at the top of the Settings list. Typing keeps only the pages that mention the words and marks them on the open page, scrolled to the first; Esc clears it, Enter opens the first page.

### System › Your network
Your network: the computers and devices this Wizard runs on, from the apps that report them. (only when an installed app adds something here).

### System › AI
AI: the AI accounts and models this Wizard uses, from the installed AI connectors. (only when an installed app adds something here).
- Setup: Private first setup (new installs start with Tinfoil). Off by default.
  - Setup: Private first setup, off

### System › Network & security
Network & security: how this Wizard is protected, e.g. disk encryption. (only when this Wizard reports it).
- Disk: one line saying whether this Wizard's disk is encrypted (e.g. by the box's security chip, or by FileVault on a Mac).
  - Disk encryption: the line written by the box itself

### System › Storage & backups
Storage & backups: disk space and backups, from their apps. (only when an installed app adds something here).

### Appearance
Appearance: the skin (look), colors, mode, background, desktop view, window opacity, and Try new features.
- Skins: every color plus your own skins; + New skin makes your own (name, base skin, color), which the agent can change ('change my <name> skin so…'). A skin is a look only, never features. Some add Mode (Dark/Light) and Background.
  - Skins: every color and your own skins; + New skin adds one
  - Mode: Dark or Light, for skins that have both
  - Background: Plain, pictures, or (some skins) your own image with Choose image
  - Shell view: desktop only: how this desktop is laid out, chosen per device
  - Desks: the classic desktop: a top bar, desks of windows
  - AI apps: chats in a sidebar on the left, the chat in the middle, apps on the right (like the ChatGPT and Claude apps); the standard desktop view
- Windows › Window opacity: a slider for how see-through every window and app is, on this device; Use skin default puts it back.
- Desktop: Bottom app bar on desktop (the narrow layout at any width), Chats left, Apps right, and Send and go. All off.
  - Desktop: three switches, off by default
- Advanced › Import skin JSON: apply a skin file (up to 8 KB) on this device.
- Text size: Small to Larger, this device.

### Try new features
Try new features: see Feature switches. (only on the For testers channel, when there are switches).
- Try new features: unfinished features to try, A to Z.
  - Try new features: see Feature switches below

### Chats & app screens
Chats & app screens: how Chats behaves and looks, which Chats app is the default, and app screens.
- After actions on your phone: after sending, archiving, snoozing or marking unread on the phone, Stay on this chat or go Back to chats list. Desktop chats stay open.
- Offline › Keep chats on this device (switch wizard/keep-chats-offline): Recent 50 or All chats, saved with pictures for offline, on mobile data too unless Wi-Fi only is on.
- Reply style: a note that each agent keeps its own reply style; tell the agent how you like replies and it remembers.
- Working threads › Sort Working: the order of the Working section in Chats, the same on phone and desktop.
- Inbox: the 3 things that matter now (ranked; pings at most hourly, never 03:00-08:30) and Smart inbox: only what needs you (the rest waits in Sent). Replies: Short answer first. All off.
  - Inbox: the 3 things that matter now, off by default
- Notifications in Chats: alerts from Notifications and apps with an inbox show as yellow threads in Chats (Open, Done, Snooze, Resolve this). Off keeps them out.
- Default Chats: which Chats app shows your chats: Wizard Chats (built in) or another Chats app installed from the Store; you confirm before it switches.
  - Store: opens the Store to get another Chats app
- Temporary chats › Offer Incognito: lets you start text-only chats that are never saved, on a private agent that supports them. Off by default. (only when a private agent supports Incognito).
- Names the chat, opens it on tap.
- Your app screens: apps whose screen you (or the agent) changed; Use original goes back to the app's own screen and keeps your version's files. (only when an app has your own screen).
- Workspace sync › Same workspaces on every device: the same desks and apps on all your devices (layout and current desk stay per device), plus Recently closed desks with Reopen. (when the box supports it).

### Notifications
Notifications: per app, Badge (a count on its icon) or Chats (its alerts arrive as threads in Chats). Saved on this device.
- Per app: Badge or Chats. On your phone: what buzzes Android.

### Voice & typing
Voice & typing: speech-to-text, which microphone the phone uses, the text selection menu, and the desktop's voice buttons.
- Voice transcription: which speech-to-text service this Wizard uses and whether it is ready.
  - Your speech-to-text service: its name and status
- Text selection menu: what it offers on selected words in a chat (Copy, Share, Save, Quote, Ask AI, Search, Select all), your reply shortcuts, and where Save goes.
  - Reply shortcuts: pills that quote the words plus a line in your reply
  - Save: the words and a link back, to the app you pick
  - Quote: quote the words in your reply
- Top bar › Show every voice button: New voice chat, Dictate and Tell the computer next to the desktop mic. Off: in the mic's menu (right-click or hold), ⌥V, ⌥D, ⌥C. (desktop).
- Microphone: which mic the phone records with: Phone mic only, Any connected mic, or a specific Bluetooth/USB/headset mic when it is connected. (Android app).

### Devices
Devices: phone access over Tailscale (QR), each paired phone with last seen, Unpair, Pair another. (owner only).
- Device access: connect a phone (scan the QR). Your phones: each with last seen and Unpair (removes it on Tailscale). Pair another phone shows the code again.
  - Pair another phone: opens the pairing pane again
  - Turn off device access: asks, then every device loses access (chats stay); if the installer runs Tailscale it only opens Tailscale, to remove devices there

### Connections
Connections: the agents on this Wizard, what each one may use, how apps are linked to each other, and other Wizards you can switch to. (owner only).
- The App Manager's own view: each agent, the apps it may use (Disconnect, Reconnect, agent access), app-to-app links, Restore defaults.
- Wizards › Add a Wizard: connect to a Wizard on another computer; your Wizards then show in the Wizard switcher.

### Unsent & recovered
Unsent & recovered: messages that weren't sent and voice recordings that were cancelled or kept, with Retry, Play, Save and Delete. Its count shows next to the page name.
- Unsent & retained: messages and recordings this device couldn't send: Retry, Edit, Play or Save audio, Transcribe only, Copy transcript, Open thread, Delete; Retry all if several.
- Recovered & cancelled recordings: voice recordings you cancelled or that were saved after a problem, to play, send or delete.

### Resources
Resources (AI usage on older builds): what's left of each AI account, CPU, memory and storage; tap a row for details.
- The resource bars (server CPU, memory, disk; AI accounts); tap one for details and a manual refresh.

### Schedules
Schedules: jobs the agent runs on a timer (e.g. a daily summary), with their next and last run, Run now, New schedule and Import from Hermes. (only when this Wizard supports schedules).
- The scheduled jobs with their timing, next run and last result; tap one to edit, pause, Run now or delete.
  - New schedule: make a new timed job
  - Import from Hermes: bring over schedules from your own Hermes

### About & updates
About & updates: update WizardOS (Automatic, Ask me or Off), the release channel (For everyone or For testers), versions, connection status, and Gestures & help.
- WizardOS (server): version and status, and Check for updates. Updates: Automatic (quiet nights), Ask me, or Off. Channel: For everyone (tested 3 days) or For testers (every release). A ready update shows Install. Wizard for Mac: version, Check for updates, Update and restart.
  - WizardOS updates: Installation, Schedule and Release channel together, as compact rows
  - Automatic: installs 1–5 a.m. your time, when Wizard is quiet
  - Ask me: once a day: Install now, Tonight or Skip
  - For testers: every new release as soon as it's out; shows Try new features
  - For everyone: releases testers have used for about 3 days
  - Check for updates: looks right now instead of waiting for the ~10 min cache
  - Apps: every installed app with its version and the newest, Update now, Retry, Hold, and Automatic / Ask me for app updates (Automatic checks and updates apps every hour)
- Tell the team about failed updates: when an app or WizardOS update fails, your Wizard files a bug for the team (or adds to the open one) with the versions and the error; the notification says so. Off by default.
  - What it sends: the exact error and version numbers a failed update files for the team
- Wizard: this device's connection and address; interface and server update apart. Technical details: interface revision. Gestures & help: How Wizard works (phone), keys guide (desktop). Android adds Recording, Reply notifications, app version.
  - Connected: this device's connection to your Wizard
  - Recording: Android: recording keeps going with the screen off
  - Reply notifications: Android: a notification when the agent answers a chat you sent from the phone
  - Phone app (Android) {version}: Android: the app's version; tap to update it
- Which build of WizardOS this is, for test builds: the commit it was built from and how far it is behind main. (test builds).
- Connection › Change Wizard: connect the phone app to another Wizard (scan its QR code or type its address). (Android app).

### Phone
Phone: things only the Android app can do: Wizard Everywhere (floating orb), side button, voice typing, Wizard ID, Downloads, the orb switcher. (Android app only).
- Identity › Wizard ID: your Wizard ID, a signing key that stays on this phone, with its backup state; tap to set it up. (Android app).
- Assistant: Wizard Everywhere floats a Wizard button over other apps (tap to talk, drag to move; Android asks first); Voice typing & screenshots lets the orb type into any app; Side button: hold it to talk, even when locked. (Android app).
  - Voice typing & screenshots: shown when Wizard Everywhere is on
- Orb switcher: choose what holding or swiping the orb offers on the phone. (phone).
- Downloads: files you downloaded in Wizard apps, with their progress; reopens the Downloads sheet. (Android app).

## Feature switches (Settings › Try new features)

Settings › Try new features lists unfinished features A to Z, each 'by <author>'. Only on the For testers channel; on For everyone they stay hidden, off. The same switches are in the WizardOS Tracker app (Try it). Choices follow the owner to every device.

- **Answers to your questions in Inbox**: With the verdict.
- **Ask AI checks notes**: Notes, chats.
- **Box status**: Read-only box_* tools.
- **Chat beside Inbox and Sent**: One agent chat.
- **Compact Settings and skin editing**: Icon menu, skin Edit.
- **Done chats in one line**: Tap to open.
- **Ignored offers stop asking**: They lapse.
- **Installed app files lock**: Can the agent edit app files. Where: Settings › Privacy.
- **Keep chats on this device**: For offline. Where: Settings › Chats & app screens › Keep chats on this device.
- **Keep the disk from filling up**: Clears caches, warns.
- **Links open in apps**: X posts in Social.
- **Looks**: Whole windows.
- **Phone steps in Devices**: Tailscale, app, pair.
- **Projects**: They come first.
- **Reply while offline**: Sends on reconnect.
- **Scheduled app checks**: Reads one app on a timer, no agent run. Only the owner approves one. Where: Settings › Schedules › App checks.
- **Secure credential cards**: Keys by card.
- **Send chat files in fewer taps**: Share on file cards; Messages +.
- **Set up an external drive**: Photos to USB.
- **USB phone**: usb_phone_* tools.
- **Voice calls in apps**: Voice calls.
- **Wizard menu under its name**: Phone.
- **Working chats in Inbox**: At its bottom.

Switches that are ordinary settings or views, not tester switches:
- **Notifications in Chats**: Alerts as threads. Where: Settings › Chats & app screens › Notifications › Notifications in Chats (on for everyone).
- **Different shell view - AI apps**: Three columns. Where: desktop: Settings › Appearance › Shell view › AI apps (Desks is the other choice). (desktop only).
- **Send and go**: On desktop, sending opens a fresh chat. Where: Settings › Appearance › Desktop.
- **Short answer first**: One-line answer first. Where: Settings › Chats & app screens › Replies.
- **Tell the team about failed updates**: Files update bugs. Where: Settings › About & updates › Updates › Tell the team about failed updates.
- **Private first setup**: New installs start on Tinfoil. Where: Settings › AI › Setup.
- **Bottom app bar on desktop**: Any width. Where: Settings › Appearance › Bottom app bar on desktop.
- **Chats left, Apps right**: Wide. Where: Settings › Appearance › Desktop.
- **Share feature counts**: Shares tried switches. Where: Settings › Privacy › Feature counts.
- **Smart inbox: only what needs you**: Only what blocks you. Where: Settings › Chats & app screens › Smart inbox: only what needs you.
- **Inbox: the 3 things that matter now**: Hourly ping. Where: Settings › Chats & app screens › Inbox: the 3 things that matter now.

No longer switches (owners and old chats may still name them):
- On for all: Open chat bar; Background chats listed; Reply to one task; Apps beside AI Chats; Softer unread rows; Rail AI usage; Resources show what's left; Lines between drafts; Archive on the Sent tab; Clearer unread rows and a waiting mark; Radio lists for stacked questions; Pick a time for Set a reminder; Accent reply buttons; One title bar across apps; Nebula Inbox surfaces; Unread chats open at the latest reply; Archived opens inside Sent; In-chat send; Paused reply capsule; Lighter desktop Chats; Triple tap AI chats for a New chat; Sent's running count; Swap sides button; Quiet app updates; About & updates in rows; Best for lines in the model menu; Working clock in chats; Wizard switcher always at top left; Clear restarts; First-time tips; Reply link card at the top; Fixed desktop orb; Phone icons for AI Chats and Messages on desktop; Inbox counts unread chats; Alert cards in one row; Devices page in Settings; Approved phone navigation; Rail Settings gear; Cool glowing tag icons in AI chats; Install on build replies; Chat actions that fit the moment; Long-task done note; Resources looks like the folder menu; Alerts look like alerts; Messages tile opens the app's filters; Muted-neon outline icons in AI chats; App icons open in Wizard; Bigger text and Text size; Calm offline card; Now playing; One-tap Snooze; One app frame; App Store in Apps menu; Search Try new features; Alerts as equal cards; Big phone bar icons; Smaller phone bar icons; Tell me when Hermes is behind; Desktop keys refresh; Zoom buttons; Preview apps your agent builds; Clear status marks in Chats; Subject avatars in Chats; No agent name, one agent; Reply buttons under a folded reply; Bar tab reads AI chats; Tidier Try new features; Archive stays archived; Tags tab once you add one; Repair the agent's Wizard connection; Bar: short names; Hold cards within thumb reach; Agent does Google setup; Filled phone bar; Send some answers; Chat header; Messenger in Recent; Tag icons; Icons for every tag; Folders instead of tags; Orb sees what you watch; App header; Notifications like a Mac; App ×; Choose what buzzes your phone; Full screen Exit capsule; Orb in every app; Phone bar in a narrow window; App Store as a panel; Reply shortcuts; Inbox and Sent tabs; Short app names in app lists; Menu points at its slot; Load apps when their desk is shown; Slim chat rows; Check for updates; One UI icon count; Plain plus on New chat; Swipe pop-ups away; Link card inside the reply.
- **Menu hint on the Messages tile**: dropped.
- **Apps column follows the split**: dropped.
- **Summary or full reply**: opt-in now.
- **Scan to add a Wizard**: on for all: Add a Wizard leads with Scan QR code.
- **Pinned apps menu**: on for all: Pinned, View all apps, Get.
- **App rail on the left**: on for all: desktop apps column on the left.
- **AI chats pill bar**: on for all: Inbox · Sent · Archived at the bottom by the +.
- **Tags open as chat lists**: on for all: a tag lists its chats, each marked Inbox, Sent or Archived.
- **Lit phone bar**: on for all: names every slot, lit tab.
- **Links in Apps**: on for all: a phone chat link opens in Apps; Back returns to the chat.
- **Didn't need me tap**: on for all: a vote chip under the last reply.
- **One menu on the bar**: on for all: Messenger, Apps and AI Chats share one menu.
- **Back to the thread you came from**: on for all: desktop ‹ <thread> goes back up a link.
- **Mark done finishes it**: on for all: archives when nothing else waits; tells the agent.
- **Buttons that tick things off in apps**: on for all: a reply button can tick an app step.
- **Apps borrow the meeting mic**: on for all: apps use the mic while a meeting records.
- **Automatic chat tags**: on for all: chats tagged by topic.
- **Catch me up clears Sent**: on for all, any age.
- **Open the holding app**: on for everyone: the update banner opens an app holding unsaved work.
- **Archive on top**: removed: Archive is always the last Chats section.
- **AI Chats**: removed: Chats keeps today's header, title and Inbox dropdown.
- **Side button opens the Agent chat**: removed: the side button starts a new Wizard chat.
- **Phone media player**: on for all: Music and Podcasts use the lock-screen player.
- **Chat replies as Chats notifications**: on for all: Android chat replies come under Chats.
- **New chat quick links**: on for all: quick links in a new chat.
- **Phone Apps panel**: on for all: tap Apps for Pinned and Recent.
- **Pin to top**: on for all: pins stay first in Inbox.
- **Get set up list in Setup**: on for all: Setup lists optional accounts to connect.
- **Reply buttons**: on for all: a tap answers.
- **Five-choice first chat**: on for all: a first chat opens with five choices to tap.
- **Backup health in Resources**: on for all: Home › Resources › Health.
- **Ask before sharing feature counts**: on for all: Share feature counts waits for your Share tap.
- **Add an app: search the App Store too**: on for all: Add an app on the desktop also lists App Store apps.
- **Result reader**: on for all: a private model files how each background task ended.
- **Install sheet recommends private AI**: on for all: personal-data apps recommend a private agent.
- **Agent access under the browser boundary**: on for all: Agent access picks agents per account app.
- **Channels in Chats**: on for all: Chats has Inbox, Tags and Sent; a tag shows chats as posts.
- **Why a reply failed**: on for all: Chats › Errors and the thread say why a reply failed.
- **Thread tracker**: retired: Needs you shows on the reply that needs the owner and in Inbox.
- **Working chats wait in Sent**: on for all: waits in Sent › Working with its spinner.
- **One quiet phone notification**: on for all: no Ready line, push is the Messenger Unread line.
- **Stop write loops**: on for all: repeated saves are held back.
- **Apps in Updates**: on for all: Settings › About & updates › Apps.
- **Shorter app updates**: on for all: an app update stops the app once, for seconds.
- **Wizard for Mac in About & updates**: on for all: a Wizard for Mac group in About & updates.
- **Reply to Telegram and Slack chats**: on for all: reply in Chats to a Telegram or Slack chat via that app.
- **Models from your connectors**: removed: the model menu lists every connected AI's models.
- **Instant home-screen apps**: on for all: Android home icons open on their last screen.
- **Instant phone notifications**: on for all: Android notifications arrive in seconds.
- **Phone recovery mode**: on for all: Android, after a frozen start.
- **Links wait for a tap**: on for all: desktop, a link waits on a card until you tap Open.

## How do I…

- **Turn on a new feature (or get them first)?** Settings › About & updates › Channel › For testers (if not already), then Settings › Try new features › the feature's switch.
- **Turn on Channels?** Nothing to turn on: in Chats tap Folders (Inbox · Folders · Sent); your channels and General are there. (Older boxes: Channels / Activity tabs at the top.)
- **Make Wizard update automatically?** Settings › About & updates › Updates › Automatic (installs overnight, never during a chat). For apps: Settings › About & updates › Apps › Automatic (updates apps every hour).
- **Is my Mac app (Wizard for Mac) up to date?** Wizard for Mac only: Settings › About & updates › Wizard for Mac shows its version; Check for updates, Update and restart (a ready one), Download (a full release).
- **Update now?** When an update is ready, the card at the top of Settings shows Install (or Install now); tap it. 'Interface updated · Reload' just reloads the screen.
- **Use Wizard on my phone?** Settings › Phones & devices: scan its QR code with the Wizard phone app (needs Tailscale).
- **Change the look?** Settings › Appearance › Skins; + New skin to make your own.
- **Switch the desktop layout?** Settings › Appearance › Shell view: AI apps (standard) or Desks.
- **Get alerts in Chats or as badges?** Settings › Notifications, per app; Notifications in Chats (Settings › Chats & app screens) must be on for Chats.
- **Find a message that didn't send?** Settings › Unsent & recovered.
- **See AI usage or server load?** Home's resource bars, or Settings › Resources.
- **Add another Wizard?** Settings › Connections › Wizards › Add a Wizard.
- **Install an app?** Open the App Store (desktop: Apps column › + Add an app › Get more; phone: swipe the orb up › Get more), open the app, Get.
- **See keyboard shortcuts?** Desktop: ⌥/ or hold ⌥.
- **Why would I want private AI?** Claude and ChatGPT keep what you send on their servers; private AI runs in sealed hardware (Tinfoil) that nobody else, not even us, can see into. Settings › Privacy › Why it matters.
