# Sigenergy  monitoring with a Divoom Pixoo 64

An *easy-to-use Divoom 64x64 display integration* for Sigenergy inverters, battery and DC charger.  A Python-based script that is used to monitor your Sigenergy ESS locally over Modbus TCP: solar production, battery and grid power.

## Requirements

- A Divoom Pixoo 64 ([on Aliexpress](https://www.aliexpress.com/item/1005007087358680.html))
- Python 3.10 or later with the pixoo & pymodbus packages.
- **Modbus TCP enabled** and firmware compatible with your model. Tested on a **Sigenergy SigenStor EC 8.0 SP AU**
- Your inverter's IP address. Might be useful to reserve its IP address in your router.


Python only requires two addtional packages installed - pixoo & pymodbus
```
pip install -r requirements.txt
```
Testing was conducted with:

- Python 3.12.9
- pixoo 0.10.0
- pymodbus 3.16.1

## Tested configurations

I have a **Sigenergy SigenStor EC 8.0 SP AU** Inverter and **1x 8kWh battery**.

The Modbus register mapping is based on one document I found online. I am not sure if I am allowed to share the files, but you can search for them using their names. 

```
Sigenergy Modbus Protocol
Version: V2.10
Release date: 2026-11-03
```


### Example operation


**Starting up, showing grid off border**

![sample 1](sample2.jpg)


**In operation**

![sample 2](sample1.jpg)

**Operation showing energy coming off the grid with added temperature readings**

![sample 2](sample3.jpg)

**Operation showing inverter getting warm under load**

![sample 2](sample4.jpg)

The plot at the bottom of the display is based on my 8kWh Invertor. This will need changing depending on your own Invertor.