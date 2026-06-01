#!/bin/bash

# Wireless Hotspot Setup Script for Raspberry Pi
# Uses NetworkManager (nmcli)

SSID="royspss"
PASSWORD="raspberry123"
INTERFACE="wlan0"

echo "Setting up wireless hotspot..."

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo "Please run as root (use sudo)"
    exit 1
fi

# Check if NetworkManager is installed
if ! command -v nmcli &> /dev/null; then
    echo "NetworkManager not found. Installing..."
    apt update && apt install -y network-manager
fi

# Stop any existing hotspot
nmcli connection down Hotspot 2>/dev/null
nmcli connection delete Hotspot 2>/dev/null

# Create the hotspot
echo "Creating hotspot with SSID: $SSID"
nmcli device wifi hotspot ifname "$INTERFACE" ssid "$SSID" password "$PASSWORD"

# Set to auto-connect on boot
nmcli connection modify Hotspot connection.autoconnect yes
nmcli connection modify Hotspot connection.autoconnect-priority 100

echo ""
echo "===== Hotspot Setup Complete ====="
echo "SSID:     $SSID"
echo "Password: $PASSWORD"
echo "Interface: $INTERFACE"
echo ""
echo "Hotspot will start automatically on boot."
echo "=================================="
