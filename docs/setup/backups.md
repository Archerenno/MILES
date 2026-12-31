# Encrypted backups

A backup can't be restored without its passphrase. Keep the passphrase in your password manager: there is no recovery and no second key.

## Check that your passphrase opens a backup

Do this last, once there is a backup, and again after you change the passphrase. It is the only way to know that the copy in your password manager is the right one.

```
uv run miles backup verify --ask-passphrase
```

Paste the passphrase from your password manager. Nothing shows as you paste. MILES restores the newest backup of this install into a temporary folder inside your private folder, checks it and removes it again. Your data isn't touched, and MILES can stay open.

- `The backup is good` means the passphrase works.
- If it says the passphrase doesn't open the backup, compare the one in your password manager with `MILES_BACKUP_PASSPHRASE` in `.env`. In `.env`, quotes, `#` and spaces at the ends can change the value. A backup made before you changed the passphrase still needs the old one.

To check another file, give its path: `uv run miles backup verify "D:\example\file.milesbackup"`. Without `--ask-passphrase`, MILES uses `MILES_BACKUP_PASSPHRASE` if it is set.
