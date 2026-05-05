# Network status dashboard

## What

A simple LCD dashboard for a home rack showing current availability of services.

Completely vibe-coded via LLM, expect zero inventive content.

## Why

What to do with a 2012 Raspberry Pi with the initial 256 MB RAM? Still works, but does not really have a compute for anything complex nowadays.

## Requirements

### Raspbian/Apt

```sh
apt-get install libopenjp2-7 python3-dev python3-rpi.gpio python3-spidev libfreetype-dev fonts-freefont-ttf python3 python3-pip python3-pil libjpeg-dev zlib1g-dev libfreetype6-dev liblcms2-dev libopenjp2-7 libtiff5 
```

```sh
# if spi module is missing, enable it via raspi-config
lsmod | grep spi 
```

### Python level

- see the attached [`requirements.py`](./code/requirements.txt)
- Luma - https://luma-lcd.readthedocs.io/

## Hardware

- 3D models
  - Raspberry Pi 1 case
    - [Pavel_l](https://www.thingiverse.com/Pavel_l) - https://www.thingiverse.com/thing:6862765
  - ILI9488
    - [Rico0260](https://www.thingiverse.com/Rico0260) - https://www.thingiverse.com/thing:5239951
  - ILI9488 case 
    - [`./3dmodels/ili9488_case.3mf`](./3dmodels/ili9488_case.3mf)

- wiring
  - pinout
    - https://luma-lcd.readthedocs.io/en/latest/hardware.html#ili9488
  - pwm background and image test
    - https://coxxect.blogspot.com/2025/02/ili9488-spi-lcd-on-raspberry-pipython.html
  - LED backlight intensity
    - PWM attempts resulted in LCD flicker -> abandoned
    - a trimmer was added to the LED pin

## Result

![LCD photo](./docs/20260502_223401_crop.jpg)

Trimmer for the brightness regulation

![GPIO trimmer](./docs/lcd_backlight_trimmer.jpg)
