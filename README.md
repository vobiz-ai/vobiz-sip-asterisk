# Connect Asterisk to Vobiz over SIP

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Asterisk 18+](https://img.shields.io/badge/Asterisk-18%2B-F68F1E.svg)](https://www.asterisk.org/)
[![Vobiz docs](https://img.shields.io/badge/Vobiz-docs-E83C00.svg)](https://www.vobiz.ai/docs/platform/sip/overview)

Make and receive calls on your Asterisk phone system (PBX) with your Vobiz number. Fill in one settings file, and a script writes the Asterisk configuration for you.

**Built with:** Asterisk with PJSIP, Vobiz SIP trunks, Bash

## How it works

### Calls out

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/outbound-dark.svg">
  <img src="./assets/outbound-light.svg" alt="A phone on your PBX dials out. Asterisk sends the call to your trunk's SIP domain and signs in, Vobiz rings the person, they answer, and Vobiz connects the call.">
</picture>

A phone on your PBX dials a number. Asterisk sends the call to your outbound trunk, signs in with your SIP username and password, and Vobiz rings the person. They see your Vobiz number.

### Calls in

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/inbound-dark.svg">
  <img src="./assets/inbound-light.svg" alt="Someone calls your Vobiz number, Vobiz sends the call to your PBX over SIP, a phone rings and is answered, and Vobiz connects the caller.">
</picture>

Someone calls your Vobiz number. Vobiz sends the call to your PBX through your inbound trunk, and your extension rings.

## Before you start

- A server with Asterisk 18 or newer that uses PJSIP, and permission to use `sudo` on it.
- A public IP address that Vobiz can reach.
- A phone or softphone already registered to your Asterisk.
- A Vobiz account with a phone number and enough balance for a test call.

> [!NOTE]
> This repo is for Asterisk that you set up with configuration files. FreePBX writes those files itself, so use the same values in its trunk screens instead.

## Set it up

### 1. In the Vobiz console: create a trunk for calls out

1. Go to **SIP Trunks** > **Outbound Trunks** > **Credentials List** and click **+ Add Credential**. Save the password now, because Vobiz doesn't show it again.
2. Go to **SIP Trunks** > **Outbound Trunks** and click **+ Create New Trunk**. Choose the credential you made, then click **Create Trunk**.
3. Copy the trunk's **SIP Domain**. The part before `.sip.vobiz.ai` is your trunk ID.

### 2. In the Vobiz console: create a trunk for calls in

1. Go to **SIP Trunks** > **Inbound Trunks** > **Origination URI** and click **+ Add Origination URI**. Enter your PBX as `host:port`, such as `203.0.113.10:5060`, and choose **UDP**.
2. Go to **SIP Trunks** > **Inbound Trunks** and click **+ Create New Trunk**. Choose your URI as the **Primary URI**, then click **Create Trunk**.
3. Open the trunk, go to **Linked Numbers**, click **Link Numbers** and choose your number. If the number is attached to a voice application, detach it first.

### 3. Open your firewall

Allow this traffic between your PBX and the [Vobiz IP addresses](https://www.vobiz.ai/docs/concepts/ip-whitelisting), in both directions:

| Traffic | Port |
|---|---|
| SIP (calls starting and ending) | UDP 5060 |
| RTP (the sound) | The UDP range in your `rtp.conf`, `10000-20000` in the sample file |

Don't open port 5060 to the whole internet. Anyone can find it, and attackers try to place calls through open phone systems.

### 4. Clone the repo and configure it

On your Asterisk server:

```bash
git clone https://github.com/vobiz-ai/vobiz-sip-asterisk.git
cd vobiz-sip-asterisk
cp .env.example .env
```

Fill in `.env` with the values under [Configuration](#configuration), then run:

```bash
./configure.sh
```

It checks your values and writes three files to `output/`. It doesn't change your Asterisk.

### 5. Add the files to Asterisk

Back up your current files, then copy the new ones:

```bash
sudo cp -a /etc/asterisk /etc/asterisk.backup
sudo install -o asterisk -g asterisk -m 640 output/*.conf /etc/asterisk/
```

If your Asterisk runs as a different user, change `asterisk` in the second command.

Add these lines to the end of `/etc/asterisk/pjsip.conf`. Leave out the first one if you already have a UDP transport on port 5060, and follow the note inside that file instead.

```ini
#include pjsip_vobiz_transport.conf
#include pjsip_vobiz.conf
```

Add this line to the end of `/etc/asterisk/extensions.conf`:

```ini
#include extensions_vobiz.conf
```

In the same file, find the context your phones use, and add this line to it. Phones in that context can then call out through Vobiz.

```ini
include => vobiz-outbound
```

### 6. Reload Asterisk

```bash
sudo asterisk -rx "core reload"
sudo asterisk -rx "pjsip show endpoint vobiz"
```

The second command should show your trunk's address, ending in `.sip.vobiz.ai:5060`.

### 7. Test it

> [!WARNING]
> These are real calls, and calls out are billed.

1. **Call out:** from a phone on your PBX, dial your mobile with `+` and the country code. Your mobile rings and shows your Vobiz number. Answer it, and check that you can hear each other.
2. **Call in:** from your mobile, call your Vobiz number. Your extension rings. Answer it, and check the sound again.

## Configuration

| Variable | Required | Default | Description |
|---|---|---|---|
| `VOBIZ_TRUNK_ID` | Yes | | Your outbound trunk's SIP domain, without `.sip.vobiz.ai`. |
| `VOBIZ_SIP_USERNAME` | Yes | | The username of your SIP credential. |
| `VOBIZ_SIP_PASSWORD` | Yes | | Its password. Type it exactly as it is, without quotes. |
| `VOBIZ_NUMBER` | Yes | | Your Vobiz number, with `+` and the country code. Vobiz rejects calls from numbers that aren't on your account. |
| `EXTENSION` | Yes | `1001` | The extension that rings when someone calls you. |
| `PUBLIC_IP` | Yes | | The public IP address of your PBX. |
| `LOCAL_NETWORK` | Yes | `192.168.0.0/16` | Your local network. Phones inside it reach the PBX directly. |

## Files

| File | What it does |
|---|---|
| `configure.sh` | Checks `.env` and fills in the templates. |
| `templates/pjsip_vobiz.conf` | The trunk for calls out, and the addresses allowed to send calls in. |
| `templates/pjsip_vobiz_transport.conf` | The port Asterisk listens on, and your public IP address. |
| `templates/extensions_vobiz.conf` | What happens to calls out and calls in. |

## Run the tests

The tests load these files into a real Asterisk and make calls to a fake Vobiz on the same computer. Use a Linux computer with Asterisk installed but not running. They place no real calls.

```bash
pip install -r tests/requirements.txt
pytest
```

## Troubleshooting

To see the SIP messages while you test, run `sudo asterisk -rx "pjsip set logger on"`. Turn it off again with `off`.

| Problem | Likely cause | Fix |
|---|---|---|
| `407 Proxy Authentication Required` again and again | The SIP username or password is wrong | Correct them in `.env`, then repeat steps 4 to 6. |
| `403 Forbidden` on a call out | The caller ID isn't a number on your account | Check `VOBIZ_NUMBER`. |
| No reply from Vobiz | The firewall blocks SIP, or the trunk ID is wrong | Check port 5060 and `VOBIZ_TRUNK_ID`. |
| `488 Not Acceptable Here` | The two sides share no audio format | Keep `allow=ulaw,alaw` in `pjsip_vobiz.conf`. |
| Calls in never reach your PBX | The number isn't linked to the inbound trunk, or the firewall blocks Vobiz | Check **Linked Numbers** on the trunk, then the firewall. |
| Asterisk answers a call in with `401` | The call came from an address that isn't in the list | Compare the `match` lines with the current [Vobiz IP addresses](https://www.vobiz.ai/docs/concepts/ip-whitelisting). |
| The call connects, but there's no sound or only one side hears | The firewall blocks RTP, or the public IP address is wrong | Check the RTP ports, `PUBLIC_IP` and `LOCAL_NETWORK`. If you change either address, restart Asterisk. |

## Before you go to production

- **Control who can call out.** Any phone in a context that includes `vobiz-outbound` can call any country. Limit the dial pattern to the countries you need.
- **Never include `vobiz-outbound` in `from-vobiz`.** Callers could then make calls that you pay for.
- **Use strong passwords for your phones.** A guessed phone password is the most common way attackers place calls at your cost.
- **Protect `.env` and `output/`.** They hold your SIP password. Delete `output/` after you copy the files.
- **Check the address list from time to time.** Vobiz can add addresses, and calls from a missing one are refused.

## Learn more

- [SIP trunking on Vobiz](https://www.vobiz.ai/docs/concepts/sip-trunking)
- [Outbound trunks](https://www.vobiz.ai/docs/platform/sip/outbound-trunks)
- [Inbound trunks](https://www.vobiz.ai/docs/platform/sip/inbound-trunks)
- [Origination URI](https://www.vobiz.ai/docs/platform/sip/origination-uri)

## Support

- **A problem with this example:** [open an issue](https://github.com/vobiz-ai/vobiz-sip-asterisk/issues).
- **Your account, your trunks or a live call:** in the [Vobiz Console](https://console.vobiz.ai), click **Support** > **Submit a Ticket**. Include the call UUID and the time of the call. Never share your SIP password or Auth Token.
- **Platform status:** [status.vobiz.ai](https://status.vobiz.ai)

## License

[MIT](./LICENSE) © Vobiz
