---
layout: post
title: "HDMI ARC: how I got it wrong, then finally understood the acronym"
date: 2026-12-14
categories: [home, av]
tags: [hdmi, arc, earc, sonos, playbar, ps5, apple-tv, optical]
---

I wanted better sound and picture from a simple living-room setup: Apple TV, PS5, a Sonos Playbar, and a TV with no optical port. I ended up learning what the **A** in ARC really means. Here is the path, wrong turns included. I worked through it in a conversation with Claude.

## Step 1: the setup I had

The Playbar only has an **optical** input. My TV has no optical output. So I had built a chain of boxes: both sources into an HDMI hub, then an HDMI/optical splitter, which fed the TV over HDMI and the Playbar over optical.

![Original setup](/assets/images/hdmi-arc/arc-01-original-setup.svg)

It worked, but I wanted to know if it could be better.

## Step 2: what was wrong with it

Everything flowed one way, source to TV, with the audio split off in the middle. The problems:

- **Optical is limited.** Stereo PCM or Dolby Digital 5.1. No Atmos, no lossless. The Playbar can't do better anyway, but the PS5 sends PCM, which over optical means stereo.
- **Two extra boxes** (hub and splitter), so more handshake and EDID problems waiting to happen.
- **No 4K120/VRR** for the PS5 through that chain.
- **The TV's own apps** had no way to reach the Playbar at all.
- The TV's **eARC port was not used for anything useful.**

## Step 3: the better topology

Plug the sources straight into the TV and let the TV do the switching. Then pull the audio back out of the TV with an **ARC-to-optical converter**.

I already owned a cheap "HDMI 2.0b Converter, HDMI to HDMI + Audio & ARC" box, so I tried it.

## Step 4: it didn't work

The TV simply did not see the converter. No audio device, nothing.

The checklist I went through:

1. Cable from the TV's **HDMI1 eARC** to the converter's **HDMI OUT**, with nothing on HDMI IN.
2. Converter powered over USB.
3. HDMI-CEC enabled on the TV.
4. TV sound output set to ARC/eARC (and eARC set to ARC-only if the TV has the option).
5. TV unplugged from the mains for 60 seconds so ARC negotiates again at boot.
6. A short, decent HDMI cable.
7. TV digital audio out set to **Dolby Digital**.

The culprit was step 1. I had plugged the TV into the converter's **HDMI IN**, which felt logical: the TV is the thing receiving the signal, so it should go where the signal comes in. I moved the cable to **HDMI OUT**, and the TV detected the converter immediately.

## Step 5: the "wait, that makes no sense" moment

I had just plugged the TV into the port labelled **OUT**, to get audio that comes out of the **optical** port. My mental model was "IN, box, OUT", with arrows only going one way:

![Naive mental model](/assets/images/hdmi-arc/arc-02-naive-model.svg)

Audio coming *into* a port named OUT? That looked backwards.

## Step 6: the explanation

HDMI port names describe the direction of the **video**. "OUT" means "video leaves here toward a display." The converter's OUT port is the one that faces the TV.

**ARC** stands for **Audio Return Channel**. It sends audio in the *opposite* direction on that same cable, from the TV back to the device. The TV treats the converter like a soundbar or AV receiver. The converter then takes that returned audio and puts it on the optical port.

![ARC explained](/assets/images/hdmi-arc/arc-03-arc-explained.svg)

So one cable, two directions:

| What | Direction | Why |
|---|---|---|
| Video | converter → TV | the port is called OUT because video leaves it |
| Audio (ARC) | TV → converter | the "return" in Audio Return Channel |

The converter's HDMI IN is only for a video source you want to pass through to the TV. In this setup, it stays empty.

## Final setup

![Final setup](/assets/images/hdmi-arc/arc-04-final-setup.svg)

- Apple TV in HDMI2, PS5 in HDMI3: the TV switches, the PS5 gets full HDMI 2.1 features.
- TV HDMI1 (eARC) to the converter's OUT port.
- Converter optical to the Playbar.
- TV digital audio out set to **Dolby Digital**, so the Playbar gets 5.1.
- TV apps now play through the Playbar too.

## What I learned

- **Port labels describe the video direction, not the audio.** ARC reverses audio on the same cable.
- **ARC is not eARC.** ARC covers stereo PCM and compressed 5.1 (Dolby Digital / DTS). eARC adds lossless audio and Atmos.
- **Optical is the real ceiling here.** Because the Playbar is optical-only, it caps out at Dolby Digital 5.1 regardless of what the TV could send.
- If I ever want Atmos or lossless, a Sonos Arc, Arc Ultra or Beam (gen 2) takes eARC directly over HDMI, no converter needed. For now, no purchase required.
- If sound drops after a power cut or a TV update, re-check the TV's digital audio out (Dolby Digital) and power-cycle the converter. ARC handshakes sometimes need a nudge.
