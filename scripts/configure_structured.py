"""Create a private local environment without overwriting existing credentials."""
from pathlib import Path
from secrets import token_hex


def main():
    root = Path(__file__).resolve().parents[1]
    template = (root/".env.example").read_text(encoding="utf8")
    for marker in ("CHANGE_DB_PASSWORD", "CHANGE_GRAPH_PASSWORD"):
        template = template.replace(marker, token_hex(24))
    try:
        with (root/".env").open("x", encoding="utf8") as f:
            f.write(template)
    except FileExistsError:
        print("Existing .env retained. Check missing keys against .env.example.")
    else:
        print("Created local .env. Keep this file private and backed up.")


if __name__ == "__main__":
    main()
