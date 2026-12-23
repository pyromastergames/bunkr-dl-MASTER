import time
import os
import shutil
from pathlib import Path

DOWNLOAD_DIR = Path(__file__).parent / "Downloads"
DRIVE = "C:\\"
REFRESH_SECONDS = 2


def get_folder_stats():
    total_size = 0
    file_count = 0

    for path in DOWNLOAD_DIR.iterdir():
        if path.is_file():
            try:
                total_size += path.stat().st_size
                file_count += 1
            except (PermissionError, FileNotFoundError):
                pass

    return total_size, file_count


def format_size(size):
    return (
        f"{size / (1024**3):.3f} GB "
        f"({size / (1024**2):,.1f} MB)"
    )


def get_drive_stats():
    usage = shutil.disk_usage(DRIVE)
    return usage.total, usage.used, usage.free


def main():
    if not DOWNLOAD_DIR.exists():
        print(f"Folder not found: {DOWNLOAD_DIR}")
        return

    starting_size, starting_count = get_folder_stats()

    try:
        while True:
            current_size, current_count = get_folder_stats()
            total, used, free = get_drive_stats()

            os.system("cls")

            print("=" * 60)
            print("             DOWNLOAD FOLDER MONITOR")
            print("=" * 60)

            print(f"\nFolder: {DOWNLOAD_DIR}")
            print(f"\nDownload folder size: {format_size(current_size)}")
            print(f"Total files:           {current_count}")

            print("\nGROWTH SINCE MONITOR STARTED")
            print(f"Space added: {format_size(current_size - starting_size)}")
            print(f"New files:   {current_count - starting_count}")

            print("\nC: DRIVE SPACE")
            print(f"Total capacity: {format_size(total)}")
            print(f"Used space:     {format_size(used)}")
            print(f"Free space:     {format_size(free)}")
            print(f"Used:           {(used / total) * 100:.1f}%")

            print("\nRefreshing every 2 seconds.")
            print("Press Ctrl+C to exit.")

            time.sleep(REFRESH_SECONDS)

    except KeyboardInterrupt:
        print("\nMonitor stopped.")


if __name__ == "__main__":
    main()