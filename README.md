# Yavar

Personal AI assistant for Arch Linux + niri. Phase 1: UI shell only (no model).

## Project structure

```
yavar/
├── yavar.py               # entry point: app id, single-instance toggle, pid file
├── core/
│   ├── config.py          # provider, URL, model, key and prompt settings
│   ├── prompts.py         # default system and fallback prompts
│   ├── providers.py       # Ollama and OpenAI-compatible providers (streaming)
│   ├── responder.py       # rolling memory, JSON parsing, fallbacks
│   ├── conversations.py   # multi-chat storage with a protected main chat
│   ├── commands.py        # main-chat control commands
│   └── storage.py         # legacy single-chat storage
├── ui/
│   ├── window.py          # window shell, shortcuts, sending
│   ├── sidebar.py         # conversation drawer
│   ├── chat_view.py       # message list, streaming UI, selection
│   ├── message_row.py     # bubble, hover actions and context menu
│   ├── empty_state.py     # welcome screen
│   ├── settings_view.py   # provider and prompt settings
│   ├── text.py            # RTL text helper
│   ├── widgets.py         # Cairo-drawn glowing orb
│   └── style.css          # deep navy and violet theme, Vazirmatn font
├── requirements.txt
└── README.md
```

The UI never decides replies: it calls `Responder.get_response_stream()`.

## Persistence

Each conversation is saved under `~/.local/share/yavar/chats/` with an
index at `~/.local/share/yavar/index.json`. The main chat is protected.
Clearing a chat (button or `Ctrl+L`) empties only the current conversation.

## UI stack

- **GTK4 + Libadwaita** for modern widgets, dark color scheme and toasts.
- **Cairo** for the glowing orb drawn with gradients.
- **GTK CSS** (`ui/style.css`) for the theme, gradients and hover states.
- **Vazirmatn** font for Persian text.

UI details: welcome screen with quick-prompt chips, chat bubbles with
avatars and timestamps, per-message right-to-left detection, and a
header with the brand and a settings button. The input bar supports a
text-file attachment and a stop button while a reply streams.

Message options: copy a message, copy the whole chat, regenerate the
latest reply, delete a message, and select one or more messages to copy
or delete them together. A right-click context menu and hover buttons
both open these actions. A confirmation dialog protects multi-message
deletion. Toasts confirm copy, delete and stop actions.

## Persian text

The UI uses the **Vazirmatn** font family (installed under
`~/.local/share/fonts/Vazirman/`) for good Persian rendering. The input is
RTL, and each message picks RTL or LTR from its content.

## Install dependencies

On Arch Linux:

```bash
sudo pacman -S python-gobject gtk4 libadwaita
```

No network or API dependencies in this phase.

## Run manually

```bash
python3 /home/<user>/Desktop/projects/ai/yavar/yavar.py
```

Replace `<user>` with your username (for example `mojtaba`).

## Test

1. Start the app.
2. Type a message in the input box and press Enter (or click Send).
3. The message appears as a user bubble on the right.
4. The reply appears as an assistant bubble on the left with the orb avatar,
   as `Yavar (test mode): ...`.
5. Click the clear button (or press `Ctrl+L`) to empty the history.
6. Press `Escape` to hide the panel and `Ctrl+Q` to quit.

## niri configuration

Add these lines to `~/.config/niri/config.kdl`:

```kdl
spawn-at-startup "python3" "/home/<user>/Desktop/projects/ai/yavar/yavar.py"

window-rule {
    match app-id=r#"yavar"#
    open-floating true
    default-column-width { fixed 470; }
    default-window-height { fixed 1030; }
    default-floating-position x=0 y=0 relative-to="right"
    geometry-corner-radius 0
    clip-to-geometry true
    focus-ring { width 0; }
    border { width 0; }
}
```

Fix the path: replace `<user>` with your username.

`Gtk.Application(application_id="yavar")` sets the app-id to `yavar`,
so the `match app-id=r#"yavar"#` rule matches this window and opens it
floating.

### Toggle like the notepad

Running `python3 /home/<user>/Desktop/projects/ai/yavar/yavar.py` again toggles the window
(show/hide) instead of starting a second instance.

### Desktop launcher and keybind

A desktop entry is installed at `~/.local/share/applications/yavar.desktop`,
with the icon at `~/.local/share/icons/hicolor/scalable/apps/yavar.svg`.
It launches Yavar with:

```bash
gtk-launch yavar
```

To toggle Yavar from the keyboard, add this to your niri config:

```kdl
binds {
    Mod+Y hotkey-overlay-title="Toggle Yavar" { spawn "gtk-launch" "yavar"; }
}
```

`Mod+Y` was the wallpaper bind in DMS. It is changed to `Mod+Alt+Y` in
`~/.config/niri/dms/binds.kdl`.
