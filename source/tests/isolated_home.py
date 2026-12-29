"""A throwaway user folder for tests, so they never reach the real MSFS settings or SkyTune data."""
import os


def isolate(home):
    """Point every user-folder variable at `home` and return the MSFS 2024 settings folder inside it.
    Windows ignores HOME, so setting only that sends a test to the real %APPDATA%. Restore os.environ afterwards."""
    roaming = os.path.join(home, "AppData", "Roaming")
    os.environ.update(HOME=home, USERPROFILE=home, APPDATA=roaming, LOCALAPPDATA=os.path.join(home, "AppData", "Local"),
                      XDG_CONFIG_HOME=os.path.join(home, ".config"))
    return os.path.join(roaming, "Microsoft Flight Simulator 2024")
