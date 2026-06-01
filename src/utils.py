import serial
import time

def command_to_string(command,port):
    """
    Converts a command dictionary to a string representation.
    """

    pass

def valve_translate(peptide_seq:str, valve_dict:int):
    pass


def send_command(command:str, port_name='/dev/ttyUSB0'):
    ser = serial.Serial(
        port=port_name,  # Change this to your USB-to-serial converter's port
        baudrate=9600,  # Match the pump's settings
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=1  # Optional: Timeout for read/write
        )
    if ser.is_open:
        ser.write(command.encode('ascii'))  # Send ASCII command
        response = ser.read(1000)  # Read response (adjust size as needed)
        return response
    else:
        print("Serial port is not open.")
    

def get_device_status():
    """
    Retrieves the status of the syringe pump.
    """
    response = send_command("/1Q\r")
    # b'\xff/0@\x03\r\n' is busy
    if response == b'\xff/0@\x03\r\n':
        return False
    elif response == b'\xff/0`\x03\r\n':
        print("Done!")
        return True

def wait_for_completion():
    """
    Waits for the syringe pump to complete its operation.
    """
    status = get_device_status()
    while not status:
        time.sleep(0.5)
        status = get_device_status()

def calculate_steps(required_volume, syringe = 5000):
    '''
    given a syringe and a required volume, calculate the steps
    Total step is 6000 for any syringe
    Args:
        required_volume: volume to aspirate or dispense in uL
        syringe: volume of the syringe in uL (default is 5000 uL)
    Returns:
        steps: number of steps to move the syringe
    '''
    steps = int((required_volume / syringe)*6000)

    return steps