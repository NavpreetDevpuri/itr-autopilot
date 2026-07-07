# private/ — your data only (git-ignored)

Everything in this folder is **ignored by git** except this `README.md` and
`input.example.yaml`. This tool is **multi-user**: each person is a *profile*
folder, so you can file for several people without their data mixing.

## Layout

```
private/
├── README.md               # committed
├── input.example.yaml      # committed template (fake numbers)
└── <profile>/              # one folder per user (git-ignored)
    ├── .env                # that user's PAN + session cookie
    ├── input.yaml          # that user's figures
    ├── base_draft.json     # that user's portal-prefilled base draft
    ├── documents/          # source statements (Form 16, broker P&L, AIS, bank…)
    ├── out/                # generated payloads / API responses (auto-created)
    └── submissions/        # final uploaded JSON + ITR-V acknowledgement (ACK*.pdf)
```

Use **snake_case** for the profile name, e.g. `navpreet_singh_devpuri`.

## Add a user

```bash
name=jane_doe
mkdir -p "private/$name/documents" "private/$name/submissions"
cp .env.example "private/$name/.env"              # paste that user's cookie + PAN
cp private/input.example.yaml "private/$name/input.yaml"
```

Drop their statements in `private/$name/documents/`, then run `/file-itr`
(the Cursor command reads them and fills `input.yaml`), or edit it by hand.

## Run for a user

```bash
python -m itr_auto.cli --list-profiles          # see all profiles
python -m itr_auto.cli -p jane_doe --validate    # build + validate
python -m itr_auto.cli -p jane_doe --send         # save the draft (writes!)
python -m itr_auto.cli -p jane_doe --view         # read back the server draft
```

If there is only **one** profile, `-p` is optional (it's auto-selected). You can
also set `ITR_PROFILE=jane_doe` instead of passing `-p`.

> Tip: keep last year's ITR acknowledgement **and** this year's `ACK*.pdf` in
> `submissions/` — last year's has your brought-forward loss and asset opening
> values.
