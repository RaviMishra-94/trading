# import os
# import sys
# sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from core.angelone.angelOne_scrip_master import download_store_delete_csv as angelone_db_updater
from core.xts.xts_scrip_master import download_store_delete_csv as xtx_db_updater

def update_database():
    angelone_db_updater()
    xtx_db_updater()


if __name__ == "__main__":
    update_database()
