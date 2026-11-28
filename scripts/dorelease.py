import os
import sys
import re
from pathlib import Path
from subprocess import check_output, call, CalledProcessError, DEVNULL
from difflib import Differ
import requests
import json

red_begin = "\033[91m"
red_end = "\033[0m"
bold_begin = "\033[1m"
bold_end = red_end

gitroot = Path(check_output(["git", "rev-parse",
                             "--show-toplevel"]).decode().strip())


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def check_git_status():
    ret = call(["git", "diff-index", "--quiet", "HEAD", "--"])
    if ret > 0:
        print("{}There are unstaged changes in the working tree.{}\n"
              "Are you sure you want to continue?".format(
                  red_begin, red_end
              ))
        wait_for_ret()


def chdir():
    scriptpath = Path(sys.argv[0])
    scriptdir = scriptpath.parent or Path(".")
    os.chdir(str(scriptdir))


def parse_version_string(ver):
    try:
        ver = tuple(map(int, ver.split(".")))
        if len(ver) != 3:
            raise ValueError
        return ver
    except ValueError:
        die("Invalid version string. Please provide a version of the form "
            "X.Y.Z (all integers).")


def wait_for_ret():
    try:
        input("Hit return to continue or ^C to cancel ...")
    except KeyboardInterrupt:
        die("\nCancelled")


def diff_lines(old, new):
    d = Differ()
    diff = list(d.compare(old, new))
    for line in diff[:]:
        if line.startswith(" "):
            diff.remove(line)

    return diff


def update_readme():
    branch = check_output(["git", "rev-parse",
                           "--abbrev-ref", "HEAD"]).decode().strip()
    print("Current branch is '{}'".format(branch))
    wait_for_ret()

    readmefn = gitroot / "README.rst"

    with open(readmefn) as oldreadme:
        oldrmtext = oldreadme.readlines()

    newrmtext = []
    for line in oldrmtext:
        if any(("travis-ci.org" in line, "coveralls.io" in line,
                "ci.appveyor.com" in line)):
            line = line.replace("master", branch)
        newrmtext.append(line)

    diff = diff_lines(oldrmtext, newrmtext)

    if not diff:
        print("No changes required in README.")
        wait_for_ret()
        return False

    print("".join(diff))
    print("{}The above changes will be written to README.rst{}".format(
        red_begin, red_end
    ))
    wait_for_ret()
    with open(readmefn, "w") as readme:
        readme.writelines(newrmtext)
    return True


def update_info(newver):
    infofn = gitroot / "nixio" / "info.json"
    with open(infofn) as infofile:
        infodict = json.load(infofile)

    verstring = infodict["VERSION"]
    newverstring = re.sub(r"[0-9\.a-z]+", newver, verstring)

    if newverstring == verstring:
        print("No changes required in info.json")
        wait_for_ret()
        return False

    oldrelstring = infodict["RELEASE"]
    newrelstring = "{} Release".format(newverstring)

    print("VERSION: '{}' → '{}'".format(verstring, newverstring))
    print("RELEASE: '{}' → '{}'".format(oldrelstring, newrelstring))
    print("{}The above changes will be written to info.json{}".format(
        red_begin, red_end
    ))
    wait_for_ret()
    with open(infofn, "w") as infofile:
        infodict["VERSION"] = newverstring
        infodict["RELEASE"] = newrelstring
        json.dump(infodict, infofile, indent=4)

    return True


def update_pyproject(newver):
    toml_fn = gitroot / "pyproject.toml"
    with open(toml_fn) as tomlfile:
        toml_content = tomlfile.read()

    old_version_line = None
    new_toml_content = []
    for line in toml_content.splitlines(keepends=True):
        if line.strip().startswith("version ="):
            old_version_line = line.rstrip('\n')
            new_line = re.sub(r'version = "[^"]*"', f'version = "{newver}"', line)
            new_toml_content.append(new_line)
        else:
            new_toml_content.append(line)

    if old_version_line is None:
        print("Could not find version line in pyproject.toml")
        wait_for_ret()
        return False

    new_toml_content_str = "".join(new_toml_content)
    if new_toml_content_str == toml_content:
        print("No changes required in pyproject.toml")
        wait_for_ret()
        return False

    print("pyproject.toml: '{}' → 'version = \"{}\"'".format(old_version_line, newver))
    print("{}The above changes will be written to pyproject.toml{}".format(
        red_begin, red_end
    ))
    wait_for_ret()
    with open(toml_fn, "w") as tomlfile:
        tomlfile.write(new_toml_content_str)

    return True


def update_ci_confs(newver):
    change = False
    travisfn = gitroot / ".travis.yml"
    if travisfn.exists():
        nixbranch = ".".join(newver.split(".")[:-1])
        with open(travisfn) as travisconf:
            oldconf = travisconf.readlines()

        newconf = []
        for line in oldconf:
            if "NIX_BRANCH" in line:
                line = re.sub(r"1\.[0-9\.]+[0-9\.a-z]+(dev){0,1}", nixbranch, line)
                line = line.replace("master", nixbranch)
            newconf.append(line)

        diff = diff_lines(oldconf, newconf)

        if len(diff) == 0:
            print("No changes required in .travis.yml")
            wait_for_ret()
        else:
            print("".join(diff))
            print("{}The above changes will be written to .travis.yml{}".format(
                red_begin, red_end
            ))
            wait_for_ret()
            with open(travisfn, "w") as travisconf:
                travisconf.writelines(newconf)
            change = True

    # Appveyor is currently not building NIX so let's not bother changing

    # appveyorfn = gitroot / "appveyor.yml"
    # with open(appveyorfn) as avconf:
    #     oldconf = avconf.readlines()

    # newconf = []
    # for line in oldconf:
    #     if "NIX_VERSION" in line:
    #         line = re.sub(r"'[1-9\.a-z]+'", "'" + newver + "'", line)
    #     newconf.append(line)

    # diff = diff_lines(oldconf, newconf)

    # if len(diff) == 0:
    #     print("No changes required in appveyor.yml")
    #     wait_for_ret()
    # else:
    #     print("".join(diff))
    #     print("{}The above changes will be written to appveyor.yml{}".format(
    #         red_begin, red_end
    #     ))
    #     wait_for_ret()
    #     with open(appveyorfn, "w") as avconf:
    #         avconf.writelines(newconf)
    #     change = True

    return change


def tag_head(newverstr):
    try:
        tagcommitstr = newverstr + "^{commit}"
        tagrev = check_output(["git", "rev-parse", tagcommitstr],
                              stderr=DEVNULL)
        headrev = check_output(["git", "rev-parse", "HEAD"])
        if tagrev != headrev:
            die("Tag or object named {} already exists "
                "and is not current HEAD.".format(newverstr))
        tagexists = True
    except CalledProcessError:
        tagexists = False

    if tagexists:
        print("HEAD already tagged with {}".format(newverstr))
        return

    print("{}Tagging current commit with '{}'{}".format(
        red_begin, newverstr, red_end))
    print("[{}$ git tag {}{}]".format(red_begin, newverstr, red_end))
    wait_for_ret()
    ret = call(["git", "tag", newverstr])
    if ret > 0:
        die("Error during 'git tag' operation.")


def print_appveyor_urls():
    print("Hit return to print the URLs for the latest wheels on Appveyor.")
    print("If the build is still running, you can wait until it's finished.")
    wait_for_ret()

    apiurl = "https://ci.appveyor.com/api/"
    account = "achilleas-k"
    project_name = "nixpy-um2sy"

    url = os.path.join(apiurl, "projects", account, project_name)
    r = requests.get(url)

    projects = json.loads(r.text)
    build = projects["build"]
    for job in build["jobs"]:
        if job["status"] == "success":
            artifacts_url = os.path.join(apiurl, "buildjobs", job["jobId"],
                                         "artifacts")
            r = requests.get(artifacts_url)
            artifacts = json.loads(r.text)
            print(job["name"])
            for a in artifacts:
                print(os.path.join(apiurl, "buildjobs", job["jobId"],
                                   "artifacts", a["fileName"]))


def main():
    check_git_status()

    chdir()

    if len(sys.argv) < 2:
        die("Specify version")

    args = sys.argv[1:]

    skipchg = False
    if "--skip-changes" in args:
        print("Skipping changes for README, info, pyproject.toml, and CI configs")
        skipchg = True
        args.remove("--skip-changes")

    newverstr = args[0]
    prepline = "Preparing new release: {}".format(newverstr)
    banner = "=" * len(prepline) + "\n" + prepline + "\n" + "=" * len(prepline)
    banner = bold_begin + banner + bold_end
    print(banner)

    if not skipchg:
        chg = (update_readme() |
               update_info(newverstr) |
               update_pyproject(newverstr) |
               update_ci_confs(newverstr))
        if chg:
            print("Files have changed. "
                  "Commit these changes and rerun the script.")
            sys.exit(0)

    check_git_status()  # might have been external changes (?) check again

    tag_head(newverstr)

    print("Creating archives...")
    os.chdir(str(gitroot))
    ret = call(["python3", "-m", "pip", "install", "build"])

    if ret > 0:
        die("Error installing build tool")

    ret = call(["python3", "-m", "build"])

    if ret > 0:
        die("Error creating package")

    print("{}Package ready. See 'dist' directory under project root.{}".format(
        bold_begin, bold_end
    ))


if __name__ == "__main__":
    main()
