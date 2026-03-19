import time, logging
logging.basicConfig(level=logging.INFO)

while True:
    logging.info("Worker alive — waiting for jobs...")
    time.sleep(5)
