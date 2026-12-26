# Redirect pages

Edit `redirects/redirects.tsv` to change a destination. Regenerate the pages
and verify that the checked-in stubs match the mapping.

```sh
python3 bin/redirects.py gen
python3 bin/redirects.py check
```

Stage new files before running `nix fmt` and `nix flake check`. The
[publish workflow](.github/workflows/publish.yaml) builds the site from main.
