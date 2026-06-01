from uldaq import (get_daq_device_inventory, DaqDevice, InterfaceType,
                   DigitalPortType, DigitalDirection)
import time
try:
    from src.utils import send_command, wait_for_completion, calculate_steps
except Exception:
    from utils import send_command, wait_for_completion, calculate_steps
    

import time


def initiation():

    '''
    Initialize the syringe pump.
    '''
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Initializing syringe pump...")
    send_command("/1ZR\r")  
    time.sleep(1)


def purge(valves=[3,4,5,6,7,8,9,10,11],repeats=3,reagent_volume=2500,washing_DMF_volume=1000):
    '''
    fill the system with the reagents in each syringe
    Args:
        valves: list of valves to purge
        repeats: number of times to repeat the purge
    '''
    reagent_steps = calculate_steps(reagent_volume)
    DMF_steps = calculate_steps(washing_DMF_volume)
    # the command is /1I<valve>A3000A0G<repeats>R
    for valve in valves:

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Purging valve {valve} for {repeats} times")
        send_command(f"/1I{valve}A{reagent_steps}A0G{repeats}R\r")
        wait_for_completion()
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Washing syringe with DMF for {repeats} times")
        # wash the syringe with the DMF, dump the DMF to waste
        send_command(f"/1I6A{DMF_steps}I12A0G{repeats}R\r")
        wait_for_completion()


def add_air_gap(valve=1, air_gap_volume=5000):
    """
    Adds an air gap to the syringe to push the remaining reagents to the reaction tube.
    The void volume of the tubing is about 700 uL.
    Use valve 2 to add the air gap.
    Args:
        air_gap_volume: volume of the air gap in uL (default is 800 uL)
    Returns:
        None
    """
    # The command is /1I<valve>A<steps>A0G1
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Adding air gap of {air_gap_volume} uL")
    steps = calculate_steps(air_gap_volume)
    # Use valve 2 to add the air gap
    send_command(f"/1I2A{steps}O{valve}A0R\r")
    wait_for_completion()

def coupling(aa_valve, aa_volume,DIPEA_valve, DIPEA_volume,HBTU_valve, HBTU_volume,coupling_time=720):
    """
    Coupling reaction using the specified amino acid, DIPEA, and HBTU.
    Args:
        aa_valve: valve number for the amino acid
        aa_volume: volume of the amino acid in uL
        DIPEA_valve: valve number for DIPEA
        DIPEA_volume: volume of DIPEA in uL
        HBTU_valve: valve number for HBTU
        HBTU_volume: volume of HBTU in uL
    Returns:
        None
    """
   # Aspirate DIPEA
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Aspirating DIPEA from valve {DIPEA_valve}, volume {DIPEA_volume} uL")
    steps = calculate_steps(DIPEA_volume)
    send_command(f"/1I{DIPEA_valve}A{steps}O1A0R\r")
    wait_for_completion()

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Aspirating amino acid from valve {aa_valve}, volume {aa_volume} uL")
    # Aspirate the amino acid and deliver the amino acid to the reaction tube
    steps = calculate_steps(aa_volume)
    send_command(f"/1I{aa_valve}A{steps}I1A0R\r")
    wait_for_completion()

 

    # Aspirate HBTU
    if HBTU_volume > 0:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Aspirating HBTU from valve {HBTU_valve}, volume {HBTU_volume} uL")
        steps = calculate_steps(HBTU_volume)
        send_command(f"/1I{HBTU_valve}A{steps}O1A0R\r")
        wait_for_completion()
        # Add air gap to push the reagents to the reaction tube
    add_air_gap()

    time.sleep(coupling_time)  # Wait for the reaction to complete

    print("Coupling reaction completed.")


def deprotection(piperdine_valve=5, volume=5000, deprotection_time=300):

    """ 
    Deprotects the reaction mixture using 20% piperdine.
    Args:
        volume: volume of 20% piperdine to use in uL (default is 5000 uL)
        valve: valve number to use for deprotection (default is 5)
    Returns:
        None
    """

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Aspirating 20% piperdine from valve {piperdine_valve}, volume {volume} uL")
    steps = calculate_steps(volume)
    send_command(f"/1I{piperdine_valve}A{steps}O1A0R\r")
    wait_for_completion()
    # Add air gap to push the reagents to the reaction tube
    add_air_gap()

    # Wait for the deprotection reaction to complete
    print(f"Deprotecting the reaction mixture for {deprotection_time} seconds")
    time.sleep(deprotection_time)
    print("Deprotection completed.")


def wash_resin(repeats=3, volume=5000):
    """
    Washing protocol after coupling and deprotection.
    Args:
        repeats: number of times to wash the resin (default is 3)
    """
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Wash the resin.")
    steps = calculate_steps(volume)
    for i in range(repeats):
        send_command(f"/1I6A{steps}O1A0R\r")
        wait_for_completion()
        time.sleep(4)  # Wait for the wash to complete
        # push the remaining DMF to the reaction tube
        if i == repeats - 1:
            add_air_gap()
        vacuum_gas()
    

def wash_tubing(valves=[3,4,5,7,8,9,10,11,12],repeats=3,volume=5000):
    '''
    Aspirate DMF from valve 1
    Dispense the DMF to the designated valve to wash the tubing
    Args:
        valves: list of valves to purge
        repeats: number of times to repeat the purge
        volume: volume of DMF to use in uL (default is 5000 uL)
    '''
    steps = calculate_steps(volume)
    # wash the tubing with DMF
    # the command is /1I1A6000I<valve>A0G<repeats>R
    for valve in valves:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] washing valve {valve} for {repeats} times")
        send_command(f"/1I6A{steps}I{valve}A0G{repeats}R\r")
        wait_for_completion()
    # add air gap to push the DMF to the valve
    for valve in valves:
        add_air_gap(valve=valve, air_gap_volume=volume)
        wait_for_completion()


def vacuum_pump(vacuum=True):

    """
    Controls the gas vacuum system.
    """

    descriptors = get_daq_device_inventory(InterfaceType.USB)
    daq = DaqDevice(descriptors[0])
    daq.connect()

    # Get the digital I/O subsystem
    dio = daq.get_dio_device()

    # Configure the entire Port B as an output
    dio.d_config_port(DigitalPortType.FIRSTPORTB, DigitalDirection.OUTPUT)
    # turn on or off the vacuum
    # 0x01 is on, 0x00 is off
    if vacuum:
        dio.d_out(DigitalPortType.FIRSTPORTB, 0x01)
    else:
        dio.d_out(DigitalPortType.FIRSTPORTB, 0x00)
    # Clean up
    daq.disconnect()
    daq.release()
    pass

def vacuum_gas(sleeping_time=3):
    """
    Activates the gas vacuum for a specified duration.
    Args:
        time: duration to run the gas vacuum in seconds (default is 10 seconds)
    Returns:
        None
    """
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Activating gas vacuum for {sleeping_time} seconds")
    time.sleep(1)  # Give some time for the pump to start
    vacuum_pump(vacuum=True)
    time.sleep(sleeping_time)
    vacuum_pump(vacuum=False)


# ============================================================================
# Step-by-step (manual amino-acid) mode
# ============================================================================

class StepCycleAborted(Exception):
    """Raised when step_cycle is interrupted via its stop_event."""


def _interruptible_sleep(duration, stop_event=None, tick=0.5):
    if not stop_event:
        time.sleep(duration)
        return
    deadline = time.time() + duration
    while time.time() < deadline:
        if stop_event.is_set():
            raise StepCycleAborted("Stopped by user")
        time.sleep(min(tick, max(0.0, deadline - time.time())))


def _check_stop(stop_event):
    if stop_event is not None and stop_event.is_set():
        raise StepCycleAborted("Stopped by user")


def coupling_manual_aa(
    DIPEA_valve=4, DIPEA_volume=260,
    HBTU_valve=3, HBTU_volume=1100,
    DMF_valve=6, DMF_volume=1500,
    coupling_time=720,
    status_cb=None, stop_event=None,
):
    """
    Coupling step assuming the amino acid has already been added to the
    reaction vessel manually. The machine dispenses DIPEA (base), then HBTU
    (activator), then DMF (rinses the line and dilutes the AA), and finally
    waits for the coupling reaction to complete.
    """
    def _say(msg):
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")
        if status_cb:
            status_cb(msg)

    _check_stop(stop_event)
    _say(f"Dispensing DIPEA: {DIPEA_volume} µL from valve {DIPEA_valve}")
    send_command(f"/1I{DIPEA_valve}A{calculate_steps(DIPEA_volume)}O1A0R\r")
    wait_for_completion()

    _check_stop(stop_event)
    _say(f"Dispensing HBTU: {HBTU_volume} µL from valve {HBTU_valve}")
    send_command(f"/1I{HBTU_valve}A{calculate_steps(HBTU_volume)}O1A0R\r")
    wait_for_completion()

    if DMF_volume > 0:
        _check_stop(stop_event)
        _say(f"Rinsing line with DMF: {DMF_volume} µL from valve {DMF_valve}")
        send_command(f"/1I{DMF_valve}A{calculate_steps(DMF_volume)}O1A0R\r")
        wait_for_completion()

    _check_stop(stop_event)
    add_air_gap()
    _say(f"Coupling for {coupling_time} s")
    _interruptible_sleep(coupling_time, stop_event)
    _say("Coupling complete.")


def step_cycle(
    DIPEA_valve=4, DIPEA_volume=260,
    HBTU_valve=3, HBTU_volume=1100,
    DMF_valve=6, DMF_volume=1500,
    coupling_time=720,
    piperdine_valve=5, deprotection_volume=2500, deprotection_time=300,
    wash_repeats=3, wash_volume=2000, vacuum_time=8,
    status_cb=None, stop_event=None,
):
    """
    One full amino-acid cycle for step-by-step mode.

    Pre-condition: the user has manually added the amino acid solution to the
    reaction vessel. The machine then:
        1) dispenses DIPEA, HBTU, DMF and waits for coupling
        2) vacuums and washes the resin
        3) removes Fmoc with 20% piperidine
        4) vacuums and washes the resin

    status_cb(str)   — optional callable; called with human-readable status updates.
    stop_event       — optional threading.Event; if set, the cycle aborts cleanly
                       at the next checkpoint and StepCycleAborted is raised.
    """
    def _say(msg):
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")
        if status_cb:
            status_cb(msg)

    _say("=== Cycle start ===")
    coupling_manual_aa(
        DIPEA_valve=DIPEA_valve, DIPEA_volume=DIPEA_volume,
        HBTU_valve=HBTU_valve, HBTU_volume=HBTU_volume,
        DMF_valve=DMF_valve, DMF_volume=DMF_volume,
        coupling_time=coupling_time,
        status_cb=status_cb, stop_event=stop_event,
    )

    _check_stop(stop_event)
    _say("Vacuuming reaction vessel.")
    vacuum_gas(sleeping_time=vacuum_time)

    _check_stop(stop_event)
    _say(f"Washing resin: {wash_repeats}× {wash_volume} µL DMF")
    wash_resin(repeats=wash_repeats, volume=wash_volume)

    _check_stop(stop_event)
    _say(f"Deprotecting (20% piperidine, {deprotection_volume} µL, {deprotection_time} s)")
    deprotection(piperdine_valve=piperdine_valve,
                 volume=deprotection_volume,
                 deprotection_time=deprotection_time)

    _check_stop(stop_event)
    _say("Vacuuming reaction vessel.")
    vacuum_gas(sleeping_time=vacuum_time)

    _check_stop(stop_event)
    _say(f"Washing resin: {wash_repeats}× {wash_volume} µL DMF")
    wash_resin(repeats=wash_repeats, volume=wash_volume)

    _say("=== Cycle complete. Ready for next amino acid. ===")