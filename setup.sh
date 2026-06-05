#!/bin/bash

# =============================================================================
# SPSS Automated Peptide Synthesis System - Raspberry Pi Setup Script
# =============================================================================
# This script sets up a brand new Raspberry Pi with all necessary software
# for running the peptide synthesis system.
#
# Run with: sudo ./setup.sh
# =============================================================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
HOTSPOT_SSID="royspss"
HOTSPOT_PASSWORD="raspberry123"
HOTSPOT_INTERFACE="wlan0"
PROJECT_DIR="$HOME/BOB_public"

echo -e "${BLUE}"
echo "============================================================================="
echo "     SPSS Automated Peptide Synthesis System - Setup Script"
echo "============================================================================="
echo -e "${NC}"

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Please run this script with sudo:${NC}"
    echo "sudo ./setup.sh"
    exit 1
fi

# Get the actual user (not root)
ACTUAL_USER=${SUDO_USER:-$USER}
ACTUAL_HOME=$(eval echo ~$ACTUAL_USER)

# Full path to the conda binary. `conda init` only edits the user's ~/.bashrc,
# which is NOT sourced by `sudo -u $ACTUAL_USER ...` subshells, so calling bare
# `conda` from this root script fails with "conda: command not found". Always
# invoke conda through this absolute path instead.
CONDA_BIN="$ACTUAL_HOME/miniforge3/bin/conda"

echo -e "${YELLOW}Setup will be performed for user: $ACTUAL_USER${NC}"
echo ""

# =============================================================================
# STEP 1: Update and Upgrade System
# =============================================================================
echo -e "${GREEN}[Step 1/8] Updating and upgrading Raspberry Pi OS...${NC}"
echo "This may take a while..."

apt update
apt upgrade -y
apt dist-upgrade -y

# Install essential packages
# gcc/g++/make and libusb-1.0-0-dev are required to build the native libuldaq
# C library (the `uldaq` pip package is only a Python wrapper around it).
apt install -y \
    git \
    curl \
    wget \
    vim \
    htop \
    i2c-tools \
    usbutils \
    network-manager \
    realvnc-vnc-server \
    realvnc-vnc-viewer \
    dnsmasq \
    hostapd \
    gcc \
    g++ \
    make \
    libusb-1.0-0-dev

echo -e "${GREEN}[Step 1/8] System update complete!${NC}"
echo ""

# =============================================================================
# STEP 2: Install Miniforge (Conda for ARM)
# =============================================================================
echo -e "${GREEN}[Step 2/8] Installing Miniforge (Conda package manager)...${NC}"

# Check if conda is already installed
if command -v conda &> /dev/null || [ -x "$CONDA_BIN" ]; then
    echo -e "${YELLOW}Conda is already installed. Skipping...${NC}"
else
    # Download and install Miniforge for ARM (Raspberry Pi)
    MINIFORGE_URL="https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-aarch64.sh"
    MINIFORGE_INSTALLER="/tmp/miniforge_installer.sh"

    echo "Downloading Miniforge..."
    wget -q "$MINIFORGE_URL" -O "$MINIFORGE_INSTALLER"

    echo "Installing Miniforge..."
    chmod +x "$MINIFORGE_INSTALLER"
    sudo -u $ACTUAL_USER bash "$MINIFORGE_INSTALLER" -b -p "$ACTUAL_HOME/miniforge3"

    # Initialize conda
    sudo -u $ACTUAL_USER "$ACTUAL_HOME/miniforge3/bin/conda" init bash

    # Clean up
    rm -f "$MINIFORGE_INSTALLER"

    echo -e "${GREEN}Miniforge installed successfully!${NC}"
fi
echo ""

# =============================================================================
# STEP 3: Create Python Environment and Install Dependencies
# =============================================================================
echo -e "${GREEN}[Step 3/8] Creating Python environment and installing dependencies...${NC}"

# Source conda
source "$ACTUAL_HOME/miniforge3/etc/profile.d/conda.sh"

# Check if project directory exists
if [ -d "$ACTUAL_HOME/BOB_public" ]; then
    echo "Project directory found at $ACTUAL_HOME/BOB_public"
    cd "$ACTUAL_HOME/BOB_public"

    # Create environment from environment.yml if it exists
    if [ -f "environment.yml" ]; then
        echo "Creating environment from environment.yml..."
        sudo -u $ACTUAL_USER "$CONDA_BIN" env create -f environment.yml --yes 2>/dev/null || \
            sudo -u $ACTUAL_USER "$CONDA_BIN" env update -f environment.yml
    else
        echo "Creating spss-env environment with basic packages..."
        sudo -u $ACTUAL_USER "$CONDA_BIN" create -n spss-env -c conda-forge \
            numpy pandas scipy pip -y
    fi
else
    echo -e "${YELLOW}Project directory not found at $ACTUAL_HOME/BOB_public${NC}"
    echo "Creating spss-env environment with basic packages..."
    sudo -u $ACTUAL_USER "$CONDA_BIN" create -n spss-env -c conda-forge \
        numpy pandas scipy pip -y
fi

# Build and install the native libuldaq C library. The `uldaq` pip package is
# only a Python wrapper and fails at import time if libuldaq.so is not present
# on the system, so this must happen BEFORE the pip install below.
if ldconfig -p | grep -q libuldaq; then
    echo -e "${YELLOW}libuldaq is already installed. Skipping build...${NC}"
else
    echo "Building and installing libuldaq C library..."
    ULDAQ_SRC=""
    if [ -d "$ACTUAL_HOME/BOB_public/libuldaq-1.2.1" ]; then
        ULDAQ_SRC="$ACTUAL_HOME/BOB_public/libuldaq-1.2.1"
    elif [ -f "$ACTUAL_HOME/BOB_public/libuldaq-1.2.1.tar.bz2" ]; then
        echo "Extracting libuldaq-1.2.1.tar.bz2..."
        tar -xjf "$ACTUAL_HOME/BOB_public/libuldaq-1.2.1.tar.bz2" -C "$ACTUAL_HOME/BOB_public"
        ULDAQ_SRC="$ACTUAL_HOME/BOB_public/libuldaq-1.2.1"
    fi

    if [ -n "$ULDAQ_SRC" ]; then
        cd "$ULDAQ_SRC"
        # Build if the .so is not already present (fresh checkout).
        if [ ! -f "src/.libs/libuldaq.so.1.2.1" ]; then
            ./configure && make
        fi
        # Install directly — `make install` can fail on autotools timestamp
        # mismatches when the source tree was already built on another machine.
        SO="src/.libs/libuldaq.so.1.2.1"
        cp "$SO" /usr/local/lib/
        ln -sf /usr/local/lib/libuldaq.so.1.2.1 /usr/local/lib/libuldaq.so.1
        ln -sf /usr/local/lib/libuldaq.so.1 /usr/local/lib/libuldaq.so
        ldconfig
        cd "$ACTUAL_HOME/BOB_public"
        echo -e "${GREEN}libuldaq C library installed!${NC}"
    else
        echo -e "${RED}libuldaq source not found in $ACTUAL_HOME/BOB_public; the uldaq Python package will not work until it is built.${NC}"
    fi
fi

# Install the project in editable mode. This installs its dependencies
# (uldaq, pyserial) AND puts the `src` package on the Python path, so notebooks
# and scripts can `import src.ops` from anywhere without sys.path hacks.
echo "Installing the SPSS project (editable) and Jupyter..."
if [ -f "$ACTUAL_HOME/BOB_public/pyproject.toml" ]; then
    sudo -u $ACTUAL_USER "$CONDA_BIN" run -n spss-env pip install -e "$ACTUAL_HOME/BOB_public" jupyter
else
    echo -e "${YELLOW}pyproject.toml not found; installing dependencies directly.${NC}"
    sudo -u $ACTUAL_USER "$CONDA_BIN" run -n spss-env pip install uldaq pyserial jupyter
fi

echo -e "${GREEN}[Step 3/8] Python environment ready!${NC}"
echo ""

# =============================================================================
# STEP 4: Install Visual Studio Code
# =============================================================================
echo -e "${GREEN}[Step 4/8] Installing Visual Studio Code...${NC}"

if command -v code &> /dev/null; then
    echo -e "${YELLOW}VS Code is already installed. Skipping...${NC}"
else
    echo "Installing VS Code..."

    # Install dependencies
    apt install -y \
        apt-transport-https \
        ca-certificates \
        gnupg2 \
        software-properties-common || true

    # Add Microsoft GPG key and repository
    curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-archive-keyring.gpg || true

    if [ ! -f "/etc/apt/sources.list.d/vscode.list" ]; then
        echo "deb [arch=arm64 signed-by=/usr/share/keyrings/microsoft-archive-keyring.gpg] https://packages.microsoft.com/repos/code stable main" > /etc/apt/sources.list.d/vscode.list
    fi

    apt update
    apt install -y code || {
        echo -e "${YELLOW}Standard installation failed. Trying direct download...${NC}"
        # Alternative: Download .deb directly
        VSCODE_DEB="https://update.code.visualstudio.com/latest/linux-deb-arm64/stable"
        wget -q "$VSCODE_DEB" -O /tmp/vscode.deb || {
            echo -e "${RED}Failed to download VS Code. You can install it manually later.${NC}"
            rm -f /tmp/vscode.deb
        }
        if [ -f /tmp/vscode.deb ]; then
            apt install -y /tmp/vscode.deb || dpkg -i /tmp/vscode.deb || {
                echo -e "${YELLOW}VS Code installation had issues. You may need to install manually.${NC}"
            }
            rm -f /tmp/vscode.deb
        fi
    }

    echo -e "${GREEN}VS Code installed successfully!${NC}"
fi
echo ""

# =============================================================================
# STEP 5: Configure VNC Server
# =============================================================================
echo -e "${GREEN}[Step 5/8] Configuring VNC Server for remote access...${NC}"

# RealVNC on Raspberry Pi OS is enabled through raspi-config, not by a bare
# `systemctl enable`. raspi-config performs the extra configuration the service
# needs, so we use its non-interactive interface here.
if command -v raspi-config &> /dev/null; then
    # RealVNC's server only works under X11. The current Raspberry Pi OS
    # (Bookworm) desktop defaults to Wayland, under which the VNC service starts
    # but never serves a session. Switch the desktop back to X11 first.
    # do_wayland W1 = X11 (labwc/openbox), W2 = Wayland (wayfire).
    if raspi-config nonint do_wayland W1; then
        echo "Display server set to X11 (required by RealVNC)."
    else
        echo -e "${YELLOW}Could not switch to X11; if VNC shows a black screen, set 'X11' in raspi-config > Advanced > Wayland.${NC}"
    fi

    # do_vnc 0 = enable, 1 = disable
    raspi-config nonint do_vnc 0
    echo "RealVNC server enabled via raspi-config."
else
    echo -e "${YELLOW}raspi-config not found; enabling the RealVNC service directly.${NC}"
fi

# Make sure the service is enabled at boot and started now. These are NOT
# silenced: if VNC genuinely fails to start we want it visible in the log
# rather than a misleading "configured!" message.
systemctl enable vncserver-x11-serviced.service || true
systemctl restart vncserver-x11-serviced.service || true

# Report the real status so a failure here is obvious.
if systemctl is-active --quiet vncserver-x11-serviced.service; then
    echo -e "${GREEN}[Step 5/8] VNC Server is running!${NC}"
else
    echo -e "${RED}[Step 5/8] VNC Server is NOT running. Check: systemctl status vncserver-x11-serviced.service${NC}"
fi
echo -e "${YELLOW}Note: On first connect you may be prompted to set a VNC password, or run 'vncpasswd' as the user.${NC}"
echo ""

# =============================================================================
# STEP 6: Setup WiFi Hotspot
# =============================================================================
echo -e "${GREEN}[Step 6/8] Setting up WiFi Hotspot...${NC}"

# Try nmcli method first
echo "Creating hotspot with NetworkManager..."
nmcli connection down Hotspot 2>/dev/null || true
nmcli connection delete Hotspot 2>/dev/null || true

# Create the hotspot
if nmcli device wifi hotspot ifname "$HOTSPOT_INTERFACE" ssid "$HOTSPOT_SSID" password "$HOTSPOT_PASSWORD" 2>/dev/null; then
    # Set to auto-connect on boot
    nmcli connection modify Hotspot connection.autoconnect yes 2>/dev/null || true
    nmcli connection modify Hotspot connection.autoconnect-priority 100 2>/dev/null || true
    echo -e "${GREEN}Hotspot created successfully with NetworkManager!${NC}"
else
    echo -e "${YELLOW}NetworkManager hotspot creation failed. Using hostapd method...${NC}"

    # Stop NetworkManager for wlan0 temporarily
    nmcli device set wlan0 managed no 2>/dev/null || true

    # Stop services temporarily
    systemctl stop dnsmasq 2>/dev/null || true
    systemctl stop hostapd 2>/dev/null || true

    # Configure static IP for hotspot
    if ! grep -q "interface wlan0" /etc/dhcpcd.conf 2>/dev/null; then
        cat >> /etc/dhcpcd.conf << EOF

# WiFi Hotspot configuration
interface wlan0
    static ip_address=192.168.4.1/24
    nohook wpa_supplicant
EOF
    fi

    # Configure dnsmasq for DHCP
    cat > /etc/dnsmasq.conf << EOF
# SPSS Hotspot DHCP configuration
interface=wlan0
dhcp-range=192.168.4.2,192.168.4.20,255.255.255.0,24h
domain=local
address=/raspberrypi.local/192.168.4.1
EOF

    # Configure hostapd
    cat > /etc/hostapd/hostapd.conf << EOF
interface=wlan0
driver=nl80211
ssid=$HOTSPOT_SSID
hw_mode=g
channel=7
wmm_enabled=0
macaddr_acl=0
auth_algs=1
ignore_broadcast_ssid=0
wpa=2
wpa_passphrase=$HOTSPOT_PASSWORD
wpa_key_mgmt=WPA-PSK
wpa_pairwise=TKIP
rsn_pairwise=CCMP
EOF

    # Point hostapd to config
    echo 'DAEMON_CONF="/etc/hostapd/hostapd.conf"' > /etc/default/hostapd

    # Enable services
    systemctl unmask hostapd 2>/dev/null || true
    systemctl enable hostapd 2>/dev/null || true
    systemctl enable dnsmasq 2>/dev/null || true

    echo -e "${GREEN}Hotspot configured with hostapd!${NC}"
fi

echo -e "${BLUE}Hotspot SSID: $HOTSPOT_SSID${NC}"
echo -e "${BLUE}Hotspot Password: $HOTSPOT_PASSWORD${NC}"
echo ""

# =============================================================================
# STEP 7: Configure Serial Port Permissions
# =============================================================================
echo -e "${GREEN}[Step 7/8] Configuring serial port permissions...${NC}"

# Add user to dialout group for serial access
usermod -a -G dialout $ACTUAL_USER

# Add user to plugdev group for USB devices
usermod -a -G plugdev $ACTUAL_USER 2>/dev/null || true

# Configure udev rules for DAQ device (Measurement Computing USB devices)
if [ ! -f "/etc/udev/rules.d/50-uldaq.rules" ]; then
    cat > /etc/udev/rules.d/50-uldaq.rules << 'EOF'
# Measurement Computing USB devices
SUBSYSTEM=="usb", ATTR{idVendor}=="09db", MODE="0666"
EOF
    udevadm control --reload-rules
    udevadm trigger
fi

echo -e "${GREEN}[Step 7/8] Serial permissions configured!${NC}"
echo -e "${YELLOW}Note: User needs to log out and back in for group changes to take effect${NC}"
echo ""

# =============================================================================
# STEP 8: Create Desktop Shortcuts and Startup Scripts
# =============================================================================
echo -e "${GREEN}[Step 8/8] Creating desktop shortcuts and startup scripts...${NC}"

# Create desktop directory if it doesn't exist
DESKTOP_DIR="$ACTUAL_HOME/Desktop"
mkdir -p "$DESKTOP_DIR"

# Create desktop shortcut for main application
cat > "$DESKTOP_DIR/SPSS-Synthesis.desktop" << EOF
[Desktop Entry]
Name=SPSS Synthesis
Comment=Start Peptide Synthesis System
Exec=bash -c "cd $ACTUAL_HOME/BOB_public && source $ACTUAL_HOME/miniforge3/etc/profile.d/conda.sh && conda activate spss-env && python step_mode.py"
Icon=application-x-executable
Terminal=true
Type=Application
Categories=Science;
EOF

# Create desktop shortcut for cleaning application
cat > "$DESKTOP_DIR/SPSS-Cleaning.desktop" << EOF
[Desktop Entry]
Name=SPSS Cleaning
Comment=Start Cleaning System
Exec=bash -c "cd $ACTUAL_HOME/BOB_public && source $ACTUAL_HOME/miniforge3/etc/profile.d/conda.sh && conda activate spss-env && python clean_mode.py"
Icon=application-x-executable
Terminal=true
Type=Application
Categories=Science;
EOF

# Create desktop shortcut for Jupyter
cat > "$DESKTOP_DIR/SPSS-Jupyter.desktop" << EOF
[Desktop Entry]
Name=SPSS Jupyter
Comment=Start Jupyter Notebook
Exec=bash -c "cd $ACTUAL_HOME/BOB_public && source $ACTUAL_HOME/miniforge3/etc/profile.d/conda.sh && conda activate spss-env && jupyter notebook"
Icon=application-x-executable
Terminal=true
Type=Application
Categories=Development;
EOF

# Create desktop shortcut for VS Code
cat > "$DESKTOP_DIR/VS-Code.desktop" << EOF
[Desktop Entry]
Name=VS Code
Comment=Visual Studio Code
Exec=code $ACTUAL_HOME/BOB_public
Icon=vscode
Terminal=false
Type=Application
Categories=Development;
EOF

# Set permissions for desktop files
chown $ACTUAL_USER:$ACTUAL_USER "$DESKTOP_DIR"/*.desktop 2>/dev/null || true
chmod +x "$DESKTOP_DIR"/*.desktop 2>/dev/null || true

# Create a quick start script
cat > "$ACTUAL_HOME/start_spss.sh" << 'SCRIPT'
#!/bin/bash
# Quick start script for SPSS system

cd $HOME/BOB_public
source $HOME/miniforge3/etc/profile.d/conda.sh
conda activate spss-env

echo ""
echo "=========================================="
echo "  SPSS Peptide Synthesis System"
echo "=========================================="
echo ""
echo "Options:"
echo "  1) Start Synthesis GUI"
echo "  2) Start Cleaning GUI"
echo "  3) Start Jupyter Notebook"
echo "  4) Exit"
echo ""
read -p "Select option (1-4): " choice

case $choice in
    1) python step_mode.py ;;
    2) python clean_mode.py ;;
    3) jupyter notebook ;;
    4) exit 0 ;;
    *) echo "Invalid option"; exit 1 ;;
esac
SCRIPT

chmod +x "$ACTUAL_HOME/start_spss.sh"
chown $ACTUAL_USER:$ACTUAL_USER "$ACTUAL_HOME/start_spss.sh"

echo -e "${GREEN}[Step 8/8] Desktop shortcuts created!${NC}"
echo ""

# =============================================================================
# SETUP COMPLETE
# =============================================================================
echo -e "${GREEN}"
echo "============================================================================="
echo "                    SETUP COMPLETE!"
echo "=============================================================================${NC}"
echo ""
echo -e "${BLUE}System Information:${NC}"
echo "  - WiFi Hotspot SSID: $HOTSPOT_SSID"
echo "  - WiFi Password: $HOTSPOT_PASSWORD"
echo "  - VNC Address: raspberrypi.local:1"
echo "  - Project Directory: $ACTUAL_HOME/BOB_public"
echo ""
echo -e "${YELLOW}Important Next Steps:${NC}"
echo "  1. Log out and log back in (or reboot) for group permissions to take effect"
echo "  2. Set VNC password: Run 'vncpasswd' in terminal as regular user"
echo "  3. Connect hardware: Syringe pump (USB), DAQ device (USB)"
echo ""
echo -e "${BLUE}To start the system:${NC}"
echo "  - Double-click 'SPSS Synthesis' on desktop, OR"
echo "  - Run: ~/start_spss.sh, OR"
echo "  - Run manually:"
echo "    cd ~/BOB_public"
echo "    conda activate spss-env"
echo "    python src/main.py"
echo ""
echo -e "${BLUE}To reboot now:${NC}"
echo "  sudo reboot"
echo ""
echo -e "${GREEN}Thank you for setting up the SPSS Peptide Synthesis System!${NC}"
