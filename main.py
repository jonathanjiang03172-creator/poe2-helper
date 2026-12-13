from pathlib import Path

from poe2_helper.app import Poe2HelperApp


def main() -> None:
    app = Poe2HelperApp(data_dir=Path(__file__).resolve().parent)
    app.mainloop()


if __name__ == "__main__":
    main()
