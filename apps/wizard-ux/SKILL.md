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

- **Home**: The start screen: Working, Ready, Resources bars, your apps. Desktop: AI apps view: close the open chat (✕, Esc or ⌥`) for the empty Home: message box, orb, pinned apps; Desks view: the house at the left of the top bar (⌥`). Phone: Home in the bottom bar (Home, Chats, orb, Messenger, Apps). Hold the Messenger tile to pin another app there; a sideways swipe on the Apps tile flips between your last two apps.
- **Chats**: Agent chats: Inbox and Sent tabs (Archived under Sent); Search, Filter (sorts too). + New chat. Hold or right-click a chat: Pin, Rename, Mark unread, Snooze, Archive/Restore. Desktop: AI apps view: the chats sidebar on the left (search ⌥K, + New chat ⌥N); Desks view: the Inbox count in the top bar (⌥I). Phone: Chats in the bottom bar, or hold the orb and say 'chats'.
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
- **Apps**: Every installed app, with search; each opens on its own desk (desktop AI apps view: as a panel beside the chat). Desktop: AI apps view: the Apps column on the right (pinned apps, then open ones; + Add an app lists the rest and Get more; Tidy closes apps unused for 24 h, with Undo); any view: search (⌥Space). Phone: swipe the orb up.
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
- **Apps view**: A view where every open app has its own full-screen window, with a + sheet listing Open, Installed and Get more apps.
- **Orb view**: A view where your apps float as satellites around the orb (phone Home and a desktop scene).
- **Desktop top bar (Desks view)**: Left: Home and your desks (+ New desktop). Right: search (⌥Space, also ⌘K), Talk about this (⌥S), Tell the computer (⌥C), Dictate (⌥D), New voice chat (⌥V), the Inbox count (⌥I, opens Chats), Settings (⌥,), Keys guide (⌥/). The AI apps view has no top bar.
- **Desks (phone) / desktops**: Separate spaces for apps and chats. Phone: swipe the orb sideways or tap the dots under it (long-press: all). Desktop (Desks view): the desks in the top bar, + New desktop; ⌥` or ⌥1 Home, ⌥2–⌥9 the next desks.
- **Phone orb**: Tap: talk to Wizard (tap again to send). Hold: a command for the phone (e.g. 'calendar', 'next desk', 'settings'). Swipe up: apps; down: hide the bars; sideways: desks. While recording: Cancel, Pause, Screenshot, Attach.
- **Spaces**: Named groups of chats you make (a chat can be in several); pick one in Chats' Focus strip. Ask the agent to make or fill a Space. Spaces are the channels (Chats › Tags tab at the bottom).
- **Snooze and Archive**: From a chat's menu (long-press or right-click): Snooze hides it until a time you pick (Chats › Snoozed); Archive files it (Chats › Archive); Restore brings either back. One-tap Snooze parks it at Ready's bottom.
- **Update card**: At the top of Settings (and a small pop-up on Home): Interface updated · Reload, or WizardOS update · Install / Install now, or Updating WizardOS… with progress.
- **My skin**: Your own skin, made with + New skin in Settings › Appearance › Skins; ask the agent to change it ('make my chat text a little bigger').

## Settings

Open Settings: desktop, the cog at the bottom left under the chats list (Desks view: the top-bar gear, ⌥,); phone, the gear at the top right of Home, or hold the orb and say 'settings'. Settings is a list of pages; empty pages hide. Phone and desktop show the same pages.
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
Try new features: the feature switches (see below). (only on the For testers channel, when there are switches).
- Try new features: unfinished features to try, A to Z.
  - Try new features: the feature switches, see Feature switches below

### Chats & app screens
Chats & app screens: how Chats behaves and looks, which Chats app is the default, and app screens.
- After actions on your phone: after sending, archiving, snoozing or marking unread on the phone, Stay on this chat or go Back to chats list. Desktop chats stay open.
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
- Text selection menu: what it offers on selected words in a chat (Copy, Share, Save, Quote, Look up, Search, Select all), your reply shortcuts, and where Save goes.
  - Reply shortcuts: pills that quote the words plus a line in your reply
  - Save: the words and a link back, to the app you pick
  - Quote: quote the words in your reply
- Top bar › Show every voice button: New voice chat, Dictate and Tell the computer next to the desktop mic. Off: in the mic's menu (right-click or hold), ⌥V, ⌥D, ⌥C. (desktop).
- Microphone: which mic the phone records with: Phone mic only, Any connected mic, or a specific Bluetooth/USB/headset mic when it is connected. (Android app).

### Devices
Devices: phone access over Tailscale (QR), each paired phone with last seen, Unpair, Pair another. (owner only).
- Device access: connect a phone (scan the QR). Your phones: each with last seen and Unpair (removes it on Tailscale). Pair another phone shows the code again. Turn off device access leaves Tailscale (asks; chats stay).
  - Pair another phone: opens the pairing pane again
  - Turn off device access: asks to confirm, then every device loses access until you connect one again

### Connections
Connections: the agents on this Wizard, what each one may use, how apps are linked to each other, and other Wizards you can switch to. (owner only).
- The App Manager's own view: each agent, the apps it may use (Disconnect, Reconnect, agent access), app-to-app links, Restore defaults.
- Wizards › Add a Wizard: connect to a Wizard on another computer; your Wizards then show in the Wizard switcher.

### Unsent & recovered
Unsent & recovered: messages that weren't sent and voice recordings that were cancelled or kept, with Retry, Play, Save and Delete. Its count shows next to the page name.
- Unsent & retained: messages and recordings this device couldn't send: Retry, Edit, Play or Save audio, Transcribe only, Copy transcript, Open thread, Delete; Retry all if several.
- Recovered & cancelled recordings: voice recordings you cancelled or that were saved after a problem, to play, send or delete.

### Resources
Resources (AI usage on older builds): Home's bars, the server's CPU, memory and disk and what each AI account has left; tap a bar for details.
- The resource bars (server CPU, memory, disk; AI accounts); tap one for details and a manual refresh.

### Schedules
Schedules: jobs the agent runs on a timer (e.g. a daily summary), with their next and last run, Run now, New schedule and Import from Hermes. (only when this Wizard supports schedules).
- The scheduled jobs with their timing, next run and last result; tap one to edit, pause, Run now or delete.
  - New schedule: make a new timed job
  - Import from Hermes: bring over schedules from your own Hermes

### About & updates
About & updates: update WizardOS (Automatic or Ask me), the release channel (For everyone or For testers), versions, connection status, and Gestures & help.
- WizardOS (server): version and status, and Check for updates (looks now). Updates: Automatic installs at night; Ask me waits. Channel: For everyone (tested 3 days) or For testers (every release). A ready update shows Install. Wizard for Mac: version, Check for updates, Update and restart.
  - Apps: every installed app with its version and the newest, Update now, Retry, Hold, and Automatic / Ask me for app updates (Automatic checks and updates apps every hour)
  - WizardOS (server) {version}: the installed server version
  - Automatic: updates install overnight, never during a chat
  - Ask me: nothing installs until you tap Install
  - For testers: every new release as soon as it's out; shows Try new features
  - For everyone: releases testers have used for about 3 days
  - Check for updates: looks right now instead of waiting for the ~10 min cache
- Tell the team about failed updates: when an app or WizardOS update fails, your Wizard files a bug for the team (or adds to the open one) with the versions and the error, and the notification says the team was told. Off by default.
  - Updates: Tell the team about failed updates, off by default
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

- **Answers to your questions in Inbox**: Once, with the verdict.
- **Ignored offers stop asking**: Ignored offers lapse.
- **Notifications like a Mac**: Mac-style cards.
- **Phone steps in Devices**: Not set up: Tailscale, app, pair.
- **Voice calls in apps**: Voice calls.
- **Working chats in Inbox**: At its bottom.

Switches that are ordinary settings or views, not tester switches:
- **Notifications in Chats**: Alerts as threads. Where: Settings › Chats & app screens › Notifications › Notifications in Chats (on for everyone).
- **Different shell view - AI apps**: Three columns. Where: desktop: Settings › Appearance › Shell view › AI apps (Desks is the other choice). (desktop only).
- **Send and go**: On desktop, sending opens a fresh chat. Where: Settings › Appearance › Desktop.
- **Short answer first**: One-line answer first. Where: Settings › Chats & app screens › Replies.
- **Tell the team about failed updates**: Files update bugs. Where: Settings › About & updates › Updates › Tell the team about failed updates.
- **Private first setup**: New installs start private with Tinfoil. Where: Settings › AI › Setup.
- **Bottom app bar on desktop**: Any width. Where: Settings › Appearance › Bottom app bar on desktop.
- **Chats left, Apps right**: Wide. Where: Settings › Appearance › Desktop.
- **Share feature counts**: Shares tried switches. Where: Settings › Privacy › Feature counts.
- **Smart inbox: only what needs you**: Only what blocks you. Where: Settings › Chats & app screens › Smart inbox: only what needs you.
- **Inbox: the 3 things that matter now**: Hourly ping. Where: Settings › Chats & app screens › Inbox: the 3 things that matter now.
- **Apps column follows the split**: Apps in split. Where: Settings › Appearance › Desktop.

No longer switches (owners and old chats may still name them):
- **Sent's running count**: on for all.
- **Menu hint on the Messages tile**: dropped: James's no; the tile is plain again.
- **Quiet app updates**: on for all.
- **Best for lines in the model menu**: on for all.
- **Working clock in chats**: on for all.
- **Wizard switcher always at top left**: on for all.
- **Clear restarts**: on for all.
- **Feedback step in the first chat**: on for all.
- **First-time tips**: on for all.
- **Reply link card at the top**: on for all.
- **Fixed desktop orb**: on for all.
- **Phone icons for AI Chats and Messages on desktop**: on for all.
- **Inbox counts unread chats**: on for all.
- **Alert cards in one row**: on for all.
- **Devices page in Settings**: on for all.
- **Approved phone navigation**: on for all.
- **Rail Settings gear**: on for all.
- **Cool glowing tag icons in AI chats**: on for all.
- **Install on build replies**: on for all.
- **Chat actions that fit the moment**: on for all.
- **Long-task done note**: on for all.
- **Resources looks like the folder menu**: on for all.
- **Alerts look like alerts**: on for all.
- **Messages tile opens the app's filters**: on for all.
- **Muted-neon outline icons in AI chats**: on for all.
- **App icons open in Wizard**: on for all.
- **Bigger text and Text size**: on for all.
- **Summary or full reply**: opt-in now.
- **Calm offline card**: on for all.
- **Now playing**: on for all.
- **One-tap Snooze**: on for all.
- **One app frame**: on for all.
- **App Store in Apps menu**: on for all.
- **Search Try new features**: on for all.
- **Alerts as equal cards**: on for all.
- **Big phone bar icons**: on for all.
- **Smaller phone bar icons**: on for all.
- **Tell me when Hermes is behind**: on for all.
- **Desktop keys refresh**: on for all.
- **Zoom buttons**: on for all.
- **Preview apps your agent builds**: on for all.
- **Clear status marks in Chats**: on for all.
- **Subject avatars in Chats**: on for all.
- **No agent name, one agent**: on for all.
- **Reply buttons under a folded reply**: on for all.
- **Bar tab reads AI chats**: on for all.
- **Tidier Try new features**: on for all.
- **Archive stays archived**: on for all.
- **Tags tab once you add one**: on for all.
- **Repair the agent's Wizard connection**: on for all: `wizard link` restores a stale token.
- **Bar: short names**: on for all.
- **Hold cards within thumb reach**: on for all: Folders on top, Inbox/Sent at the bottom.
- **Agent does Google setup**: on for all.
- **Filled phone bar**: on for all.
- **Send some answers**: on for all.
- **Chat header**: on for all.
- **Messenger in Recent**: on for all.
- **Tag icons**: on for all.
- **Icons for every tag**: on for all.
- **Scan to add a Wizard**: on for all: Add a Wizard leads with Scan QR code.
- **Folders instead of tags**: on for all.
- **Orb sees what you watch**: on for all.
- **App header**: on for all.
- **Choose what buzzes your phone**: on for all.
- **Full screen Exit capsule**: on for all.
- **Orb in every app**: on for all.
- **Pinned apps menu**: on for all: Pinned, View all apps, Get.
- **App rail on the left**: on for all: desktop apps column on the left.
- **AI chats pill bar**: on for all: Inbox · Sent · Archived at the bottom by the +.
- **Phone bar in a narrow window**: on for all.
- **Tags open as chat lists**: on for all: a tag lists its chats, each marked Inbox, Sent or Archived.
- **Lit phone bar**: on for all: names every slot, lit tab.
- **App Store as a panel**: on for all.
- **Links in Apps**: on for all: a phone chat link opens in Apps; Back returns to the chat.
- **Reply shortcuts**: on for all.
- **Didn't need me tap**: on for all: a vote chip under the last reply.
- **Inbox and Sent tabs**: on for all.
- **Short app names in app lists**: on for all.
- **One menu on the bar**: on for all: Messenger, Apps and AI Chats share one menu.
- **Menu points at its slot**: on for all.
- **Load apps when their desk is shown**: on for all.
- **Back to the thread you came from**: on for all: desktop ‹ <thread> goes back up a link.
- **Mark done finishes it**: on for all: archives when nothing else waits; tells the agent.
- **Buttons that tick things off in apps**: on for all: a reply button can tick an app step.
- **Apps borrow the meeting mic**: on for all: apps use the mic while a meeting records.
- **Automatic chat tags**: on for all: chats tagged by topic.
- **Slim chat rows**: on for all.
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
- **Check for updates**: on for all.
- **One quiet phone notification**: on for all: no Ready line, push is the Messenger Unread line.
- **Stop write loops**: on for all: repeated saves are held back.
- **Apps in Updates**: on for all: Settings › About & updates › Apps.
- **Shorter app updates**: on for all: an app update stops the app once, for seconds.
- **Wizard for Mac in About & updates**: on for all: a Wizard for Mac group in About & updates.
- **Reply to Telegram and Slack chats**: on for all: reply in Chats to a Telegram or Slack chat via that app.
- **Models from your connectors**: removed: the model menu lists every connected AI's models.
- **One UI icon count**: on for all.
- **Instant home-screen apps**: on for all: Android home icons open on their last screen.
- **Instant phone notifications**: on for all: Android notifications arrive in seconds.
- **Phone recovery mode**: on for all: Android, after a frozen start.
- **Plain plus on New chat**: on for all.
- **Swipe pop-ups away**: on for all.
- **Links wait for a tap**: on for all: desktop, a link waits on a card until you tap Open.

## How do I…

- **Turn on a new feature (or get them first)?** Settings › About & updates › Channel › For testers (if not already), then Settings › Try new features › the feature's switch.
- **Turn on Channels?** Nothing to turn on: in Chats tap Folders (Inbox · Folders · Sent); your channels and General are there. (Older boxes: Channels / Activity tabs at the top.)
- **Make Wizard update automatically?** Settings › About & updates › Updates › Automatic (installs overnight, never during a chat). For apps: Settings › About & updates › Apps › Automatic (checks and updates apps every hour).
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
