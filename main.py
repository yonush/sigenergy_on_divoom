"""
Reads select telemetry from a Sigen Invertor over modbus and displays it on a Divoom 64x64 display
"""

import time
from typing import Any, Iterable

from pixoo import Pixoo
from pymodbus.client import ModbusTcpClient

# configuration - move these over to the .env file eventually
SIGEN_IP = (
    "192.168.1.231"  # Modbus IP address - modbus must be enabled within the Sigen app
)
DIVOOM_IP = None  # can be set if the IP address is known
# DIVOOM_IP = "192.168.1.248"  # can be set if the IP address is known
BRIGHTNESS = 70  # 70%, can be set to 100%
REFRESH = 10  # 10second refresh period


def connect(PLC_IP: str) -> ModbusTcpClient:
    """Connect to the Sigen invertor

    Args:
        PLC_IP (string): Modbus IP address

    Returns:
        ModbusTcpClient: MOdbus TCPO connection object
    """
    try:
        client = ModbusTcpClient(PLC_IP, port=502, timeout=1)
        client.connect()
    except:
        print("Unable to communicate with the Sigenergy Invertor")
    return client


def _decode_registers(registers: Iterable[int], signed: bool) -> int:
    """converts 2x 16bit modbus words into signed/unsigned 32bit fixedpoint integer value

    Args:
        registers (Iterable[int]): 2x 16 bit words
        signed (bool): signed/unsigned?

    Raises:
        ValueError: empty register payload

    Returns:
        int: 32bit signed/unsigned fixedpoint integer
    """
    #
    values = list(registers)
    if not values:
        raise ValueError("empty register payload")
    value = 0
    for reg in values:
        value = (value << 16) | (reg & 0xFFFF)
    if signed:
        bits = 16 * len(values)
        sign_bit = 1 << (bits - 1)
        if value & sign_bit:
            value -= 1 << bits
    return value


def query_Inverter(client: ModbusTcpClient) -> dict[str, Any]:
    """Query the invertor over modbus.

    Args:
        client (ModbusTcpClient): Modbus active connection

    Returns:
        dict[str,Any]: metrics
    """
    metrics = {
        "pv_power_watts": 0,
        "house_load_power_watts": 0,
        "ess_power_watts": 0,
        "grid_active_power_watts": 0,
        "battery_state_of_charge_percent": 0,
        "plant_power_watts": 0,
        "grid_status": 0,
    }

    """
        Modbus address based on the 'Sigenergy Modbus Protocol' v2.10 release 2026-11-03 reference
        section 5, pg 7-14
    """
    # gateway or meter (connection status) 0: not connected 1: connected
    grid_status = 30_004  # u16

    # sigenergy_grid_active_power_watts Signed grid active power in watts; positive imports from grid, negative exports to grid
    grid_active_power_watts = 30_005  # s32/1000

    # sigenergy_battery_state_of_charge_percent Battery state of charge percentage (not used)
    battery_state_of_charge_percent = 30_014  # u16/100

    # sigenergy_plant_power_watts Plant power in watts (not used)
    plant_power_watts = 30_031  # s32/1000

    # sigenergy_pv_power_watts PV/solar generation power in watts
    pv_power_watts = 30_035  # s32/1000

    # sigenergy_ess_power_watts Signed Sigenergy ESS power in watts; positive charges battery, negative discharges battery
    ess_power_watts = 30_037  # s32/1000

    # sigenergy_house_load_power_watts House/load power in watts
    house_load_power_watts = 30_282  # s32/1000

    # temerpature of the battery in degrees C
    battery_temperature = 30_286  # s16/10

    # hybrid invertor temperature degrees C
    # Does nor use the plant address but the node address - currently 1
    internal_temperature = 31_003  # s16/10

    sigen_plant_id = 247  # plant node address
    hybrid_inverter_id = 1

    try:
        # =========== plant device modbus calls ===========
        result = client.read_holding_registers(
            address=pv_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["pv_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=house_load_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["house_load_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=ess_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["ess_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=grid_active_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["grid_active_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=grid_active_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["grid_active_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=battery_state_of_charge_percent, count=1, device_id=sigen_plant_id
        )
        metrics["battery_state_of_charge_percent"] = result.registers[0]

        result = client.read_holding_registers(
            address=plant_power_watts, count=2, device_id=sigen_plant_id
        )
        metrics["plant_power_watts"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=grid_status, count=1, device_id=sigen_plant_id
        )
        metrics["grid_status"] = _decode_registers(result.registers, True)

        result = client.read_holding_registers(
            address=battery_temperature, count=1, device_id=sigen_plant_id
        )
        metrics["battery_temperature"] = result.registers[0]

        # =========== hybrid inverter modbus calls ===========
        result = client.read_holding_registers(
            address=internal_temperature, count=1, device_id=hybrid_inverter_id
        )
        metrics["internal_temperature"] = result.registers[0]

    except:
        print("Modbus communications error or timeout")

    return metrics


def process_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Do some processing on the return modbus values.

    Args:
        metrics (dict[str, Any]): process metrics

    Returns:
        data (dict[str,Any]): metrics
    """

    # print(metrics) # diagnostics to the terminal
    data = {"PV": 0.0, "LD": 0.0, "GRD": 0.0, "CHG": 0.0, "BAT": 0.0, "grid": False}
    data["PV"] = max(metrics["pv_power_watts"] / 1000, 0.0)
    data["LD"] = max(metrics["house_load_power_watts"] / 1000, 0.0)
    # rounding hack
    data["GRD"] = float(f"{metrics["grid_active_power_watts"] / 1000:0.2f}")
    data["BAT"] = max(metrics["battery_state_of_charge_percent"] / 10, 0)
    data["CHG"] = metrics["ess_power_watts"] / 1000
    data["grid"] = bool(metrics["grid_status"])

    # battery cell and internal temperature
    data["TBAT"] = max(metrics["battery_temperature"] / 10, 0)
    data["TPCS"] = max(metrics["internal_temperature"] / 10, 0)
    # print(data)
    return data


def main():
    print("[.] Booting..")

    client = connect(SIGEN_IP)  # connect to the Sigen modbus

    # couple of predfined colours colors
    green = (99, 199, 77)
    red = (255, 0, 68)
    white = (255, 255, 255)
    blue = (0, 64, 255)
    teal = (0,128,128)
    cyan = (0, 204, 204)
    orange = (255, 165, 0)
    yellow = (255, 255, 0)

    # postions of the text
    Xofs1 = 6  # fist column - labels
    Xofs2 = 23  # second column - metrics
    Xofs3 = 49  # third column - temps

    Yofs1 = 6  # first row
    LH = 8  # line height

    # line graph offsets
    Xgraph = 59  # X on the right as graph moves left
    Ygraph = 58
    max_pixels = 56  # total number of pixels to draw for teh line graph

    print("[.] Starting Pixoo in connected mode")
    # Draw a blank screen for now
    pixoo = Pixoo(DIVOOM_IP)
    pixoo.draw_image(
        "grid_off.png"
    )  # default to grid power is off - used as a transition indicator

    pixoo.set_brightness(
        BRIGHTNESS
    )  # Only used sometimes if the screen isn't bright enough

    pixoo.draw_text("PV:", (Xofs1, Yofs1), cyan)
    pixoo.draw_text("99.0kW", (Xofs2, Yofs1), white)

    pixoo.draw_text("LD:", (Xofs1, Yofs1 + LH), cyan)
    pixoo.draw_text("99.0kW", (Xofs2, Yofs1 + LH), white)

    pixoo.draw_text("GRD:", (Xofs1, Yofs1 + LH * 2), cyan)
    pixoo.draw_text("99.0kW", (Xofs2, Yofs1 + LH * 2), white)

    pixoo.draw_text("CHG:", (Xofs1, Yofs1 + LH * 3), cyan)
    pixoo.draw_text("99.0kW", (Xofs2, Yofs1 + LH * 3), white)

    pixoo.draw_text("BAT:", (Xofs1, Yofs1 + LH * 4), cyan)
    pixoo.draw_text("99.0%", (Xofs2, Yofs1 + LH * 4), white)

    pixoo.draw_text("[Starting...]", (Xofs1, 49), green)
    pixoo.push()

    print("[.] Starting update loop")
    time.sleep(2)
    buffer = []

    while True:
        data = process_metrics(query_Inverter(client))

        try:
            # check the connection to the Divoom, attempt to reconnect if it fails
            if not pixoo.validate_connection():
                time.sleep(60)
                continue

            # Background, used as a grid status indicator too
            # No need to clear the display since it's screen sized
            if data["grid"]:  # grid power active?
                pixoo.draw_image("grid_on.png")
            else:
                pixoo.draw_image("grid_off.png")

            pixoo.draw_text("PV:", (Xofs1, Yofs1), cyan)
            pixoo.draw_text(f'{data["PV"]:0.2f}kW', (Xofs2, Yofs1), white)

            pixoo.draw_text("LD:", (Xofs1, Yofs1 + LH), cyan)
            pixoo.draw_text(f'{data["LD"]:0.2f}kW', (Xofs2, Yofs1 + LH), white)

            # internal operating temp -40 to 70deg c
            if data["TPCS"] > 70:  # above operating temp
                pixoo.draw_text(f'{data["TPCS"]:0.0f}C', (Xofs3, Yofs1 + LH), red)
            elif data["TPCS"] > 60:  # getting hot
                pixoo.draw_text(f'{data["TPCS"]:0.0f}C', (Xofs3, Yofs1 + LH), orange)
            elif data["TPCS"] > 50:  # getting hot
                pixoo.draw_text(f'{data["TPCS"]:0.0f}C', (Xofs3, Yofs1 + LH), yellow)
            else:
                pixoo.draw_text(f'{data["TPCS"]:0.0f}C', (Xofs3, Yofs1 + LH), teal)

            pixoo.draw_text("GRD:", (Xofs1, Yofs1 + LH * 2), cyan)
            # red - importing power from the grid, green  - exporting power to the grid
            if data["GRD"] > 0:
                pixoo.draw_text(f'{data["GRD"]:0.2f}kW', (Xofs2, Yofs1 + LH * 2), red)
            else:
                pixoo.draw_text(
                    f'{abs(data["GRD"]):0.2f}kW', (Xofs2, Yofs1 + LH * 2), green
                )

            # red - battery discharging, green  - battery charging
            pixoo.draw_text("CHG:", (Xofs1, Yofs1 + LH * 3), cyan)
            if data["CHG"] < 0:
                pixoo.draw_text(
                    f'{abs(data["CHG"]):0.2f}kW', (Xofs2, Yofs1 + LH * 3), red
                )
            else:
                pixoo.draw_text(f'{data["CHG"]:0.2f}kW', (Xofs2, Yofs1 + LH * 3), green)

            pixoo.draw_text("BAT:", (Xofs1, Yofs1 + LH * 4), cyan)
            pixoo.draw_text(
                f'{data["BAT"]:0.2f}%',
                (Xofs2, Yofs1 + LH * 4),
                white,
            )
            # bayttery operating temp -25 to 55deg c
            if data["TBAT"] > 55:  # above operating temp
                pixoo.draw_text(f'{data["TBAT"]:0.0f}C', (Xofs3, Yofs1 + LH * 4), red)
            elif data["TBAT"] > 50:  # getting hot
                pixoo.draw_text(
                    f'{data["TBAT"]:0.0f}C', (Xofs3, Yofs1 + LH * 4), orange
                )
            elif data["TBAT"] > 40:  # getting warm
                pixoo.draw_text(
                    f'{data["TBAT"]:0.0f}C', (Xofs3, Yofs1 + LH * 4), yellow
                )
            else:
                pixoo.draw_text(f'{data["TBAT"]:0.0f}C', (Xofs3, Yofs1 + LH * 4), teal)

            # plot the PV - used as an activity monitor
            buffer.insert(0, int(round(data["PV"])))
            buffer = buffer[:max_pixels]
            for index, kwh in enumerate(buffer):
                pixoo.draw_pixel((Xgraph - index, Ygraph - kwh), green)

            # Push to the display
            pixoo.push()
            time.sleep(REFRESH)
        except KeyboardInterrupt:
            print("[.] Shutting down..")
            client.close()
            return


if __name__ == "__main__":
    main()
