import os
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile

from colorama import Fore, Style, init
from tqdm import tqdm

# Initialize colorama
init(autoreset=True)


def print_banner():
    banner = f"""
{Fore.MAGENTA}
  _____                _____ _
 / ____|              / ____| |
| (___  _ __ ___  ___| (___ | | ___
 \\___ \\| '__/ _ \\/ _ \\\\___ \\| |/ _ \\
 ____) | | |  __/  __/____) | |  __/
|_____/|_|  \\___|\\___|_____/|_|\\___|

{Fore.CYAN}
    .-.     .-.     .-.     .-.     .-.     .-.     .-.     .-.     .-.
   (_  )   (_  )   (_  )   (_  )   (_  )   (_  )   (_  )   (_  )   (_  )
     /       /       /       /       /       /       /       /       /
    (       (       (       (       (       (       (       (       (
     `-'     `-'     `-'     `-'     `-'     `-'     `-'     `-'     `-'
{Style.RESET_ALL}
"""
    print(banner)


# URLs
java_url = "https://download.java.net/java/GA/jdk25.0.1/2fbf10d8c78e40bd87641c434705079d/8/GPL/openjdk-25.0.1_macos-aarch64_bin.tar.gz"
ghidra_url = "https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip"

# Paths
cwd = os.getcwd()
temp_dir = os.path.join(cwd, "ghidra_install")
applet_path = os.path.join(temp_dir, "Ghidra-OSX-Launcher-Script.applescript")
app_dir = os.path.join(temp_dir, "Ghidra.app")
jdk_dir = os.path.join(temp_dir, "jdk")
ghidra_dir = os.path.join(temp_dir, "ghidra")
applications_dir = "/Applications"

# Names
launch_script_path = os.path.join(
    temp_dir, "Ghidra.app/Contents/Resources/ghidra/support/launch.sh"
)
ghidra_run_path = os.path.join(
    temp_dir, "Ghidra.app/Contents/Resources/ghidra/ghidraRun"
)
pyghidra_run_path = os.path.join(
    temp_dir, "Ghidra.app/Contents/Resources/ghidra/support/pyghidraRun"
)


# Create temporary directory
os.makedirs(temp_dir, exist_ok=True)


class Helper:
    def add_execute_permissions(self, file_path):
        try:
            subprocess.run(["chmod", "+x", file_path], check=True)
            print(
                f"{Fore.GREEN}Added execute permissions to {file_path}{Style.RESET_ALL}"
            )
        except subprocess.CalledProcessError as e:
            print(
                f"{Fore.RED}Error adding execute permissions to {file_path}: {e}{Style.RESET_ALL}"
            )
            raise

    def download_file(self, url, dest):
        if os.path.exists(dest):
            print(
                f"{Fore.YELLOW}{dest} already exists, skipping download{Style.RESET_ALL}"
            )
            return
        try:
            print(f"{Fore.YELLOW}Downloading {url} to {dest}{Style.RESET_ALL}")

            with tqdm(
                unit="B", unit_scale=True, miniters=1, desc=url.split("/")[-1]
            ) as t:

                def reporthook(blocknum, blocksize, totalsize):
                    t.total = totalsize
                    t.update(blocknum * blocksize - t.n)

                urllib.request.urlretrieve(url, dest, reporthook)
        except Exception as e:
            print(f"{Fore.RED}Error downloading {url}: {e}{Style.RESET_ALL}")
            raise

    def extract_zip(self, file_path, dest_dir):
        try:
            print(f"{Fore.YELLOW}Extracting {file_path} to {dest_dir}{Style.RESET_ALL}")
            with zipfile.ZipFile(file_path, "r") as zip_ref:
                # zipfile.extractall() does not restore Unix permission bits,
                # so Ghidra's bundled native binaries (decompiler, demanglers,
                # etc.) would lose their execute bit. Reapply them from each
                # entry's external_attr.
                for info in zip_ref.infolist():
                    zip_ref.extract(info, dest_dir)
                    perm = info.external_attr >> 16
                    if perm:
                        os.chmod(os.path.join(dest_dir, info.filename), perm)
        except Exception as e:
            print(f"{Fore.RED}Error extracting {file_path}: {e}{Style.RESET_ALL}")
            raise

    def extract_tar_gz(self, file_path, dest_dir):
        try:
            print(f"{Fore.YELLOW}Extracting {file_path} to {dest_dir}{Style.RESET_ALL}")
            # A previous (possibly partial) extraction leaves read-only files
            # (e.g. mode 0444) that can't be overwritten; clear them first.
            for root, dirs, files in os.walk(dest_dir):
                for name in dirs + files:
                    p = os.path.join(root, name)
                    if not os.path.islink(p):
                        os.chmod(p, 0o755 if os.path.isdir(p) else 0o644)
            with tarfile.open(file_path, "r:gz") as tar_ref:
                # The "tar" filter keeps modes (needed for executables) while
                # silencing the 3.14 deprecation warning; extract() below
                # ensures owner-writable so reruns can overwrite.
                for member in tar_ref:
                    if not member.issym() and not member.islnk():
                        member.mode |= 0o200
                    tar_ref.extract(member, dest_dir, filter="tar")
        except Exception as e:
            print(f"{Fore.RED}Error extracting {file_path}: {e}{Style.RESET_ALL}")
            raise


def main():
    helper = Helper()
    try:
        # Create Ghidra.app as an empty directory first.
        subprocess.run(["osacompile", "-o", app_dir, applet_path], check=True)
        print(f"{Fore.GREEN}Created Ghidra.app at {app_dir}{Style.RESET_ALL}")

        # Replace the generic applet icon with the Ghidra icon
        icon_src = os.path.join(cwd, "icons", "icon.icns")
        icon_dst = os.path.join(app_dir, "Contents", "Resources", "applet.icns")
        shutil.copy2(icon_src, icon_dst)
        # macOS 26 osacompile sets CFBundleIconName and writes Assets.car, which
        # the system prefers over applet.icns. Remove both so our icon is used.
        plist = os.path.join(app_dir, "Contents", "Info.plist")
        subprocess.run(
            ["/usr/libexec/PlistBuddy", "-c", "Delete :CFBundleIconName", plist],
            check=False,
        )
        assets_car = os.path.join(app_dir, "Contents", "Resources", "Assets.car")
        if os.path.exists(assets_car):
            os.remove(assets_car)
        print(f"{Fore.GREEN}Set Ghidra icon{Style.RESET_ALL}")

        # Step 2: Download and extract the latest OpenJDK
        jdk_tar_path = os.path.join(temp_dir, "openjdk.tar.gz")
        helper.download_file(java_url, jdk_tar_path)
        helper.extract_tar_gz(jdk_tar_path, jdk_dir)
        jdk_extracted_dir = os.path.join(jdk_dir, os.listdir(jdk_dir)[0])
        # Place JDK in the correct location within the app bundle
        jdk_final_app_dir = os.path.join(app_dir, "Contents", "Resources", "jdk")
        shutil.copytree(jdk_extracted_dir, jdk_final_app_dir)

    except Exception as e:
        print(f"{Fore.RED}Installation failed: {e}{Style.RESET_ALL}")
        exit()

    try:
        # Step 3: Download and extract the latest Ghidra
        ghidra_zip_path = os.path.join(temp_dir, "ghidra.zip")
        helper.download_file(ghidra_url, ghidra_zip_path)
        helper.extract_zip(ghidra_zip_path, ghidra_dir)
        ghidra_extracted_dir = os.path.join(ghidra_dir, os.listdir(ghidra_dir)[0])
        # Place Ghidra in the correct location within the app bundle
        ghidra_final_app_dir = os.path.join(app_dir, "Contents", "Resources", "ghidra")
        shutil.copytree(ghidra_extracted_dir, ghidra_final_app_dir)

        # Step 5: Add execute permissions to the Ghidra launcher scripts
        helper.add_execute_permissions(launch_script_path)
        helper.add_execute_permissions(ghidra_run_path)
        helper.add_execute_permissions(pyghidra_run_path)

        # Step 6: Build native components (decompiler etc.), which the release
        # does not ship for macOS. Needs Xcode CLT and internet (Gradle wrapper).
        print(f"{Fore.YELLOW}Building native components...{Style.RESET_ALL}")
        gradle_dir = os.path.join(ghidra_final_app_dir, "support", "gradle")
        env = dict(
            os.environ,
            JAVA_HOME=os.path.join(jdk_final_app_dir, "Contents", "Home"),
        )
        subprocess.run(
            ["sh", "./gradlew", "buildNatives"], cwd=gradle_dir, env=env, check=True
        )

        print(
            f"{Fore.GREEN}Ghidra installation completed successfully!{Style.RESET_ALL}"
        )

    except Exception as e:
        print(f"{Fore.RED}Installation failed: {e}{Style.RESET_ALL}")
        exit()


if __name__ == "__main__":
    print_banner()
    main()
