# DocuTune SVG Icon Pack

A consistent outline icon set for the DocuTune interface (login, user workspace, admin/MLOps workspace).

## Style
- 24 × 24 viewBox; scalable vector SVG
- Outline / stroke icons with rounded caps and joins
- Uses `currentColor` so icons inherit the surrounding text color
- Default stroke width: 1.7
- No embedded raster images, fonts, or external dependencies

## Usage

Inline:
```html
<img src="/assets/icons/dashboard.svg" alt="Dashboard" width="20" height="20">
```

As a CSS mask or inline SVG, `currentColor` can inherit your UI theme. For an `<img>` element, set the icon's color by using it as a mask, or edit `stroke="currentColor"` to a fixed color.

Angular example:
```html
<img src="assets/icons/chat.svg" alt="Chat" class="nav-icon">
```

```css
.nav-icon {
  width: 20px;
  height: 20px;
  color: #26364a;
}
```

## Included icons
- `dashboard.svg`
- `chat.svg`
- `compare.svg`
- `documents.svg`
- `history.svg`
- `model.svg`
- `dataset.svg`
- `training.svg`
- `experiments.svg`
- `observability.svg`
- `deployment.svg`
- `users.svg`
- `settings.svg`
- `search.svg`
- `bell.svg`
- `help.svg`
- `user.svg`
- `lock.svg`
- `mail.svg`
- `eye.svg`
- `eye-off.svg`
- `upload.svg`
- `download.svg`
- `file.svg`
- `file-text.svg`
- `file-check.svg`
- `folder.svg`
- `plus.svg`
- `minus.svg`
- `x.svg`
- `check.svg`
- `chevron-down.svg`
- `chevron-right.svg`
- `arrow-left.svg`
- `arrow-right.svg`
- `external-link.svg`
- `refresh.svg`
- `filter.svg`
- `more-horizontal.svg`
- `more-vertical.svg`
- `calendar.svg`
- `clock.svg`
- `cpu.svg`
- `gpu.svg`
- `database.svg`
- `chart-line.svg`
- `chart-bar.svg`
- `activity.svg`
- `terminal.svg`
- `code.svg`
- `sliders.svg`
- `layers.svg`
- `shield.svg`
- `zap.svg`
- `warning.svg`
- `info.svg`
- `server.svg`
- `play.svg`
- `pause.svg`
- `stop.svg`
- `copy.svg`
- `trash.svg`
- `edit.svg`
- `sparkles.svg`
- `robot.svg`
- `book-open.svg`
- `globe.svg`
- `log-out.svg`
- `menu.svg`
- `maximize.svg`
- `minimize.svg`
- `message-square.svg`
- `send.svg`
- `paperclip.svg`
- `mic.svg`
- `book.svg`
- `tag.svg`
- `link.svg`
- `check-circle.svg`
- `x-circle.svg`
- `minus-circle.svg`

## Notes
These are UI icons, not a complete brand/logo system. You can recolor them with CSS or by changing `currentColor`.
