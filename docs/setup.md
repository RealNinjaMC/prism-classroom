# Setting up a classroom

Prism runs on the teacher's laptop. Students only need a browser on a phone, tablet or
laptop connected to the same network.

## What you need

- A laptop with 8 GB of memory or more and about 4 GB of free disk space, 2.5 GB of it
  for the models. Summaries need another 2 GB of memory while they are generated; on a
  4 GB laptop, run with `--no-summary`.
- Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- Optional: [Ollama](https://ollama.com/download) for full summaries.
- A microphone. A clip-on or USB microphone near the teacher gives far better captions than
  the laptop's built-in one at the front of the room.

Setup needs internet once, to download the models. After that Prism runs offline.

## macOS

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/RealNinjaMC/prism-classroom.git prism
cd prism
uv sync
uv run python scripts/download_models.py
uv run prism
```

The first time you press **Start captions**, the browser asks for the microphone. Allow it.
If macOS asks whether Python may accept incoming connections, choose **Allow**, or
students will not be able to connect.

## Windows

Install uv from PowerShell, then use the same commands:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
git clone https://github.com/RealNinjaMC/prism-classroom.git prism
cd prism
uv sync
uv run python scripts/download_models.py
uv run prism
```

When Windows Defender Firewall asks about Python, tick **Private networks** and choose
**Allow access**. If students still cannot connect, set the Wi-Fi connection's network
profile to *Private* in Settings, Network & internet.

`scripts/convert_nllb.sh` (Kannada and Hindi) is a Bash script; run it from Git Bash or
WSL.

## Linux

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/RealNinjaMC/prism-classroom.git prism
cd prism
uv sync
uv run python scripts/download_models.py
uv run prism
```

If a firewall is running, open the port: `sudo ufw allow 8000/tcp`.

## Kannada and Hindi

```bash
scripts/convert_nllb.sh
uv sync --extra translation
uv run --extra translation prism
```

The script downloads NLLB-200 and converts it to a 600 MB int8 model in
`~/.prism/models/nllb-600m-int8`. It needs about 5 GB of free space while it runs.

## Getting students connected

Prism prints the address students should open, and the teacher console shows it as a QR
code. Students must be on the same network as the laptop.

- **School Wi-Fi.** Works if the network lets devices talk to each other. Many guest and
  school networks turn on *client isolation* (also called AP isolation), which blocks this;
  students then see the page time out. Ask IT for a network without it, or use a hotspot.
- **Phone hotspot.** Turn on the hotspot on the teacher's phone, connect the laptop and the
  students to it. Captions use very little data, and no mobile data is used once everyone is
  connected because traffic stays between the devices. Most phones allow 8 to 10 devices.
- **Travel router.** A small Wi-Fi router plugged into nothing but power gives a private
  network for a whole class, with no internet needed.

If the laptop is on more than one network, Prism shows the first address it finds. Check
that the address in the QR code starts the same way as the address the students' devices
have.

## Before the lecture

1. Start Prism and open `http://localhost:8000` on the laptop.
2. Type a title for the lecture and press **New lecture**.
3. Put the QR code on the projector, or read out the address.
4. Press **Start captions** and say a sentence to check the captions appear.

## Troubleshooting

| Problem | What to try |
| --- | --- |
| The teacher console redirects to the student page | Open it on the laptop running Prism, at `localhost`, not at the network address. |
| No microphone prompt | The browser only allows the microphone on `localhost`. Check the address bar. |
| Captions lag more and more | Use the faster model: `uv run prism --asr-model base.en`. |
| The summary says *Basic summary* | Ollama is not running. Start it, or run `ollama pull qwen2.5:3b`. |
| Students' pages keep reconnecting | The network is dropping devices; try a hotspot. The page reconnects by itself. |
| `Address already in use` | Another program uses port 8000: `uv run prism --port 8080`. |
