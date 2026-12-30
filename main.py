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
    grid_status = 30004  # u16

    # sigenergy_grid_active_power_watts Signed grid active power in watts; positive imports from grid, negative exports to grid
    grid_active_power_watts = 30005  # s32

    # sigenergy_battery_state_of_charge_percent Battery state of charge percentage (not used)
    battery_state_of_charge_percent = 30014  # u16

    # sigenergy_plant_power_watts Plant power in watts (not used)
    plant_power_watts = 30031  # s32

    # sigenergy_pv_power_watts PV/solar generation power in watts
    pv_power_watts = 30035  # s32

    # sigenergy_ess_power_watts Signed Sigenergy ESS power in watts; positive charges battery, negative discharges battery
    ess_power_watts = 30037  # s32

    # sigenergy_house_load_power_watts House/load power in watts
    house_load_power_watts = 30282  # s32

    sigen_plant_id = 247  # plant node address

    try:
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
    return data


def main(client: ModbusTcpClient):
    """Main function

    Args:
        client (ModbusTcpClient): Modbus connection
    """
    print("[.] Booting..")

    # couple of predfined colours colors
    green = (99, 199, 77)
    red = (255, 0, 68)
    white = (255, 255, 255)
    blue = (0, 64, 255)
    cyan = (0, 204, 204)

    print("[.] Starting in connected mode")
    # Draw a blank screen for now
    pixoo = Pixoo(DIVOOM_IP)
    pixoo.draw_image(
        "grid_off.png"
    )  # default to grid power is off - used as a transition indicator

    pixoo.set_brightness(
        BRIGHTNESS
    )  # Only used sometimes if the screen isn't bright enough

    pixoo.draw_text("PV:", (8, 8), cyan)
    pixoo.draw_text("99.0kW", (25, 8), white)

    pixoo.draw_text("LD:", (8, 16), cyan)
    pixoo.draw_text("99.0kW", (25, 16), white)

    pixoo.draw_text("GRD:", (8, 25), cyan)
    pixoo.draw_text("99.0kW", (25, 25), white)

    pixoo.draw_text("CHG:", (8, 33), cyan)
    pixoo.draw_text("99.0kW", (25, 33), white)

    pixoo.draw_text("BAT:", (8, 41), cyan)
    pixoo.draw_text("99.0%", (25, 41), white)

    pixoo.draw_text("[Starting...]", (8, 49), green)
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

            pixoo.draw_text("PV:", (8, 8), cyan)
            pixoo.draw_text(f'{data["PV"]:0.2f}kW', (25, 8), white)

            pixoo.draw_text("LD:", (8, 16), cyan)
            pixoo.draw_text(f'{data["LD"]:0.2f}kW', (25, 16), white)

            pixoo.draw_text("GRD:", (8, 25), cyan)

            # red - importing power from the grid, green  - exporting power to the grid
            if data["GRD"] > 0:
                pixoo.draw_text(f'{data["GRD"]:0.2f}kW', (25, 25), red)
            else:
                pixoo.draw_text(f'{abs(data["GRD"]):0.2f}kW', (25, 25), green)

            # red - battery discharging, green  - battery charging
            pixoo.draw_text("CHG:", (8, 33), cyan)
            if data["CHG"] < 0:
                pixoo.draw_text(f'{abs(data["CHG"]):0.2f}kW', (25, 33), red)
            else:
                pixoo.draw_text(f'{data["CHG"]:0.2f}kW', (25, 33), green)

            pixoo.draw_text("BAT:", (8, 41), cyan)
            pixoo.draw_text(f'{data["BAT"]:0.1f}%', (25, 41), white)

            # plot the PV - used as an activity monitor
            buffer.insert(0, int(round(data["PV"])))
            buffer = buffer[:48]
            for index, kwh in enumerate(buffer):
                pixoo.draw_pixel((55 - index, 56 - kwh), green)

            # Push to the display
            pixoo.push()
            time.sleep(REFRESH)
        except KeyboardInterrupt:
            print("[.] Shutting down..")
            client.close()
            return


if __name__ == "__main__":
    main(connect(SIGEN_IP))
