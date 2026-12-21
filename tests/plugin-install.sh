#!/bin/bash
# Exercise Terminal9's installed loader in a disposable profile without a real password.
set -e
cd "$(dirname "$0")/.."
loader=${1:-/usr/share/terminal9/terminal9-plugins.bash}
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export HOME=$scratch XDG_CONFIG_HOME=$scratch/config XDG_DATA_HOME=$scratch/data
unset TERMINAL9_PLUGIN_DIR TERMINAL9_SOURCE_ROOT TERMINAL9_RESOURCE_ROOT
bundle="$scratch/test bundle"
mkdir "$bundle"
cp 9vm-kodachi.{bash,py,so} 9vm-kodachi-agreement.txt "$bundle/"
# Only the test copy substitutes authentication. Record which sudo flags it receives.
cat > "$scratch/sudo" <<'SH'
#!/bin/bash
printf '%s\n' "$*" >> "$HOME/auth.log"
[[ $1 != -n ]]
SH
chmod +x "$scratch/sudo"
sed -i "s|/usr/bin/sudo|$scratch/sudo|g" "$bundle/9vm-kodachi.py"
source "$loader"
sudo() { [[ $* == -v ]]; }
iso_dir=$XDG_DATA_HOME/terminal9/9vm-kodachi/iso
check_directions() {
    grep -Fx '   https://kodachi.cloud/downloads/' "$1"
    grep -Fx '   https://kodachi.cloud/downloads/download.php?f=xfce-iso' "$1"
    grep -Fx 'ISO DESTINATION FOLDER' "$1"
    grep -Fx "   $iso_dir/" "$1"
}
plugin "$bundle/9vm-kodachi.bash" > "$scratch/plugin.log"
check_directions "$scratch/plugin.log"
installed=$XDG_CONFIG_HOME/terminal9/plugins
for file in "$bundle"/*; do cmp "$file" "$installed/${file##*/}"; done
test -f "$installed/9vm-kodachi.bash.manifest"
declare -F 9vmsave >/dev/null
if grep -q 'terminal9-reload-on-install' "$loader"; then
    for missing in 9vm-kodachi.bash 9vm-kodachi.py; do
        rm -f "$installed/9vm-kodachi.py" "$installed/9vm-kodachi.so" \
              "$installed/9vm-kodachi-agreement.txt" "$installed/9vm-kodachi.bash.manifest"
        if [[ $missing == 9vm-kodachi.bash ]]; then rm "$installed/$missing"; fi
        plugin "$bundle/9vm-kodachi.bash" > "$scratch/repair.log"
        for file in "$bundle"/*; do cmp "$file" "$installed/${file##*/}"; done
        test -f "$installed/9vm-kodachi.bash.manifest"
        check_directions "$scratch/repair.log"
    done
fi
/usr/bin/python3 -I "$bundle/9vm-kodachi.py" install > "$scratch/install.log"
check_directions "$scratch/install.log"
test "$_9vm_kodachi_dir" = "$installed"
test -d "$XDG_DATA_HOME/terminal9/9vm-kodachi/iso"
sha256sum "$installed/9vm-kodachi-agreement.txt" | cut -d' ' -f1 | tr -d '\n' > "$XDG_DATA_HOME/terminal9/9vm-kodachi/accepted.sha256"
touch "$iso_dir/Kodachi XFCE.ISO"
# Start another shell to exercise installation with the ISO already in place.
export -f sudo
export XDG_CONFIG_HOME="$scratch/second profile"
bash -ec 'source "$1"; plugin "$2"' bash "$loader" "$bundle/9vm-kodachi.bash" > "$scratch/present.log"
/usr/bin/python3 -I "$bundle/9vm-kodachi.py" install >> "$scratch/present.log"
if grep -F 'kodachi.cloud/downloads' "$scratch/present.log"; then exit 1; fi
export XDG_CONFIG_HOME="$scratch/config"
rm "$iso_dir/Kodachi XFCE.ISO"
mv "$bundle" "$scratch/moved"
9vm-kodachi > "$scratch/headless.log"
check_directions "$scratch/headless.log"
bash -ec 'source "$1"; 9vm-kodachi gui' bash "$loader" > "$scratch/gui.log"
check_directions "$scratch/gui.log"
test "$(grep -cx -- '-k -- /usr/bin/id -u' "$HOME/auth.log")" = 4
