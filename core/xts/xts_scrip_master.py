import json
import re
import sqlite3
import pandas as pd
import os

import requests
from logzero import logger
from datetime import datetime, timedelta

script_dir = os.path.dirname(os.path.abspath(__file__))
_db_filename = os.path.join(script_dir, '../scrip_master.db')
csv_filename_cm = os.path.join(script_dir, 'xts_scrip_cm.csv')  #equity scrips
csv_filename_fo = os.path.join(script_dir, 'xts_scrip_fo.csv')  #futures and options scrips

root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
credentials_dir = os.path.join(root_dir, 'credentials')
session_file = os.path.join(credentials_dir, 'session.json')
credentials_file = os.path.join(credentials_dir, 'creds.json')

_base_url = "http://ctrade.jainam.in:3001"
_url = "/apimarketdata/instruments/master"

# CM SQL QUERIES
TABLE_NAME_CM = "xts_scrip_data_cm"
CREATE_TABLE_QUERY_CM = """
    CREATE TABLE IF NOT EXISTS {tableName}(
        ExchangeSegment TEXT,
        ExchangeInstrumentID TEXT,
        InstrumentType TEXT,
        Name TEXT,
        Description TEXT,
        Series TEXT,
        NameWithSeries TEXT,
        InstrumentID TEXT,
        PriceBandHigh TEXT,
        PriceBandLow TEXT,
        FreezeQty TEXT,
        TickSize TEXT,
        LotSize TEXT,
        c14 TEXT,
        symbol TEXT,
        isin TEXT,
        c17 TEXT,
        c18 TEXT,
        FullName TEXT,
        c20 TEXT,
        c21 TEXT,
        c22 TEXT
    );
    """.format(tableName=TABLE_NAME_CM)

INSERT_DATA_QUERY_CM = '''
    INSERT INTO {tableName} (
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize,
        c14, symbol, isin, c17, c18, FullName, c20, c21, c22
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    '''.format(tableName=TABLE_NAME_CM)

CLEAR_TABLE_QUERY_CM = 'DELETE FROM {tableName};'.format(tableName=TABLE_NAME_CM)

# FO SQL QUERIES
TABLE_NAME_FO = "xts_scrip_data_fo"
CREATE_TABLE_QUERY_FO = """
        CREATE TABLE IF NOT EXISTS {tableName}(
            ExchangeSegment TEXT,
            ExchangeInstrumentID TEXT,
            InstrumentType TEXT,
            Name TEXT,
            Description TEXT,
            Series TEXT,
            NameWithSeries TEXT,
            InstrumentID TEXT,
            PriceBandHigh TEXT,
            PriceBandLow TEXT,
            FreezeQty TEXT,
            TickSize TEXT,
            LotSize TEXT,
            UnderlyingInstrumentId TEXT,
            C15 TEXT,
            UnderlyingIndexName TEXT,
            ContractExpiration TEXT,
            StrikePrice TEXT,
            OptionType TEXT,
            FullName TEXT,
            C21 TEXT,
            C22 TEXT,
            ConciseName TEXT
        );
        """.format(tableName=TABLE_NAME_FO)

INSERT_DATA_QUERY_FO = '''
    INSERT INTO {tableName} (
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize,
        UnderlyingInstrumentId, C15, UnderlyingIndexName, ContractExpiration, StrikePrice,
        OptionType, FullName, C21, C22, ConciseName
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    '''.format(tableName=TABLE_NAME_FO)

CLEAR_TABLE_QUERY_FO = 'DELETE FROM {tableName};'.format(tableName=TABLE_NAME_FO)

def load_session():
    """
    loads session token from the session file, if expired or not present, logs in again
    session file and login credentials are in folder credentials
    """
    try:
        with open(session_file) as file:
            data = json.load(file)
            token = data.get('token')
            return token
    except FileNotFoundError:
        print(f"Session file not found at {session_file}")
    except json.JSONDecodeError:
        print(f"Error decoding JSON from the session file at {session_file}")
    except KeyError as e:
        print(f"Missing key in the session file: {e}")
    return None

def _getMasterScrip(filename, exchangeSegmentList):
    token = load_session()
    params = {
        "exchangeSegmentList": exchangeSegmentList
    }
    headers = {
        'Content-Type': "application/json",
        'Authorization': token
    }
    url = _base_url + _url
    response = requests.request("POST", url, data=json.dumps(params), headers=headers)
    response = json.loads(response.content.decode("utf-8"))

    if response is not None:
        # Open a file in write mode
        with open(os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                filename), "w") as file:
            # Write the response content to the file
            try:
                file.write(response.get("result"))
                print("Master Scrip file created for exchange segments: ", exchangeSegmentList)
            except Exception as e:
                logger.error(f"Failed to write to file: {filename} due to: {e}")
    else:
        logger.error("Failed to retrieve master scrip data for exchange segments: ", exchangeSegmentList)


def getMasterCM():
    """
    Download the master instrument list for NSE and BSE Cash instruments. (NSECM,BSECM)
    """
    try:
        _getMasterScrip(csv_filename_cm, ['NSECM', 'BSECM'])
    except Exception as e:
        logger.error("Failed to retrieve master scrip data for exchange segments: NSECM, BSECM due to {e}"
                     .format(e=e))

    return


def getMasterFO():
    """
    Download the master instrument list for NSE and BSE Futures and Options instruments. (NSEFO,BSEFO)
    """
    try:
        _getMasterScrip(csv_filename_fo, ['NSEFO', 'BSEFO'])
    except Exception as e:
        logger.error("Failed to retrieve master scrip data for exchange segments: NSEFO, BSEFO due to {e}"
                     .format(e=e))

    return


def getMaster():
    """
    Download the master instrument list for cash and future and options. (NSECM, NSEFO, BSECM, BSEFO)
    """
    getMasterFO()
    getMasterCM()
    return


def _create_table(cursor, query):
    cursor.execute(query)


def _insert_data(cursor, query, data):
    cursor.executemany(query, data)


def _clear_table(cursor, query):
    cursor.execute(query)


def create_table_cm(cursor):
    _create_table(cursor, CREATE_TABLE_QUERY_CM)


def create_table_fo(cursor):
    _create_table(cursor, CREATE_TABLE_QUERY_FO)


def insert_data_cm(cursor, data):
    """
    Inserts data into the xts_scrip_data table.

    Parameters:
    - cursor: The database cursor.
    - data: A list of tuples, where each tuple contains data for one row in the following order:
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize.
    """
    _insert_data(cursor, INSERT_DATA_QUERY_CM, data)


def insert_data_fo(cursor, data):
    """
    Inserts data into the xts_scrip_data_fo table.

    Parameters:
    - cursor: The database cursor.
    - data: A list of tuples, where each tuple contains data for one row in the following order:
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize,
        UnderlyingInstrumentId, C15, UnderlyingIndexName, ContractExpiration, StrikePrice,
        OptionType, FullName, C21, C22, ConciseName.
    """
    _insert_data(cursor, INSERT_DATA_QUERY_FO, data)


def clear_table_cm(cursor):
    _clear_table(cursor, CLEAR_TABLE_QUERY_CM)


def clear_table_fo(cursor):
    _clear_table(cursor, CLEAR_TABLE_QUERY_FO)


def _store_csv_to_sqlite(filenames: list, db_filename: str, clear_table_query: str, create_table_query: str,
                         insert_data_query: str):
    # Connect to SQLite database
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()

    try:
        _clear_table(cursor, clear_table_query)
    except Exception as e:
        logger.error("Error in clearing xts table due to: {e}".format(e=e))
    # Create table if not exists
    _create_table(cursor, create_table_query)

    for filename in filenames:
        # Read CSV file into a DataFrame
        df = pd.read_csv(filename, sep='|', dtype=str, lineterminator='\n', on_bad_lines='warn')

        # Convert DataFrame to list of tuples
        data = df.to_records(index=False)
        data = list(data)

        # Insert data into the SQLite database
        _insert_data(cursor, insert_data_query, data)
        print(f"Inserted data from {filename} into SQLite database.")

    # Commit changes and close connection
    conn.commit()
    conn.close()


def store_csv_to_sqlite_cm():
    _store_csv_to_sqlite([csv_filename_cm], _db_filename, CLEAR_TABLE_QUERY_CM, CREATE_TABLE_QUERY_CM,
                         INSERT_DATA_QUERY_CM)


def store_csv_to_sqlite_fo():
    # Connect to SQLite database
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()

    try:
        _clear_table(cursor, CLEAR_TABLE_QUERY_FO)
    except Exception as e:
        logger.error("Error in clearing xts table due to: {e}".format(e=e))
    # Create table if not exists
    _create_table(cursor, CREATE_TABLE_QUERY_FO)

    filename = csv_filename_fo
    # Read CSV file into a DataFrame

    df = pd.read_csv(filename, sep='|', names=range(23), dtype=str, lineterminator='\n', on_bad_lines='warn').dropna()

    # Convert DataFrame to list of tuples
    data = df.to_records(index=False)
    data = list(data)

    # Insert data into the SQLite database
    _insert_data(cursor, INSERT_DATA_QUERY_FO, data)
    print(f"Inserted data from {filename} into SQLite database.")

    # Commit changes and close connection
    conn.commit()
    conn.close()


def download_store_delete_csv():
    """
    Download the CSV files from the URL, store the data in SQLite database and delete the CSV files.
    """
    getMaster()
    store_csv_to_sqlite_cm()
    store_csv_to_sqlite_fo()
    os.remove(csv_filename_cm)
    os.remove(csv_filename_fo)


def get_scrip_id_from_isin(isin: str, exchange: str) -> str | None:
    """
    :param isin: ISIN of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()
    exchangeCode = 'NSECM'
    if re.match(r'^(NSE|NSECM)$', exchange, re.IGNORECASE):
        exchangeCode = "NSECM"
    elif re.match(r'^(BSE|BSECM)$', exchange, re.IGNORECASE):
        exchangeCode = "BSECM"

    try:
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_cm
                     WHERE ExchangeSegment = ? AND isin = ?
                     AND (Series = "EQ" OR Series IN ("A", "B", "X", "T"))
                     AND Name NOT LIKE '%#'""",
            [exchangeCode, isin]
        )
    except Exception as e:
        logger.log("Error in fetching scrip id from ISIN due to: {e}".format(e=e))

    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None


def get_scrip_id_from_symbol(symbol: str, exchange: str) -> str | None:
    """
    :param symbol: Symbol of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()
    exchangeCode = 'NSECM'
    if re.match(r'^(NSE|NSECM)$', exchange, re.IGNORECASE):
        exchangeCode = "NSECM"
    elif re.match(r'^(BSE|BSECM)$', exchange, re.IGNORECASE):
        exchangeCode = "BSECM"

    try:
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_cm
                     WHERE ExchangeSegment = ? AND symbol = ?
                     AND (Series = "EQ" OR Series IN ("A", "B", "X", "T"))
                     AND Name NOT LIKE '%#'""",
            [exchangeCode, symbol]
        )
    except Exception as e:
        logger.log("Error in fetching scrip id from symbol due to: {e}".format(e=e))

    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None

def get_scrip_id_from_concisename(concisename: str, exchange: str) -> str | None:
    """
    Get the ExchangeInstrumentID for a given concise name and exchange.

    :param concisename: Concise name of the scrip.
    :param exchange: Exchange of the scrip - "NSE", "NSEFO", "BSE", or "BSEFO"
    :return: ExchangeInstrumentID as a string, or None if not found
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()

    if re.match(r'^(NSE|NSEFO)$', exchange, re.IGNORECASE):
        exchangeCode = "NSEFO"
    elif re.match(r'^(BSE|BSEFO)$', exchange, re.IGNORECASE):
        exchangeCode = "BSEFO"
    else:
        logger.error(f"Invalid exchange: {exchange}")
        conn.close()
        return None

    try:
        cursor.execute(
            """SELECT DISTINCT ExchangeInstrumentID
               FROM xts_scrip_data_fo 
               WHERE ExchangeSegment = ?
                 AND (ConciseName LIKE ? OR ConciseName LIKE ?)
            """,
            (exchangeCode, f"{concisename}%", f"% {concisename}%")
        )
        row = cursor.fetchone()
    except Exception as e:
        logger.error(f"Error in fetching scrip id from concise name: {e}")
        row = None
    finally:
        conn.close()

    return row[0] if row else None


def get_scrip_id_from_fullname(fullname: str, exchange: str) -> str | None:
    """
    :param fullname: Full name of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()
    exchangeCode = 'NSEFO'
    if re.match(r'^(NSE|NSEFO)$', exchange, re.IGNORECASE):
        exchangeCode = "NSEFO"
    elif re.match(r'^(BSE|BSEFO)$', exchange, re.IGNORECASE):
        exchangeCode = "BSEFO"

    try:
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_fo
                     WHERE ExchangeSegment = ? AND FullName = ?
                  """,
            [exchangeCode, fullname]
        )
    except Exception as e:
        logger.log("Error in fetching scrip id from full name due to: {e}".format(e=e))

    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None


def get_symbol_from_id(id: str) -> str | None:
    """
    :param nse_id: NSE ID of the scrip.
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()

    try:
        cursor.execute(
            """SELECT Name
                     FROM xts_scrip_data_cm
                     WHERE ExchangeInstrumentID = ?
                  """,
            [id]
        )
    except Exception as e:
        logger.log("Error in fetching symbol from ID due to: {e}".format(e=e))

    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None


def get_fullname_from_id(id: str) -> str | None:
    """
    :param nse_id: NSE ID of the scrip.
    """
    conn = sqlite3.connect(_db_filename)
    cursor = conn.cursor()

    try:
        cursor.execute(
            """SELECT FullName
                     FROM xts_scrip_data_fo
                     WHERE ExchangeInstrumentID = ?
                  """,
            [id]
        )
    except Exception as e:
        logger.log("Error in fetching full name from ID due to: {e}".format(e=e))

    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None


if __name__ == '__main__':
    store_csv_to_sqlite_cm()
    store_csv_to_sqlite_fo()
    # print("Data stored successfully in xts_scrip_data_cm table.")
    print(get_scrip_id_from_isin('INE062A01020', 'BSE'))
    print(get_scrip_id_from_symbol('SBIN', 'NSE'))
    print(get_scrip_id_from_symbol('SBIN', 'BSE'))
    print(get_scrip_id_from_symbol('DIL', 'BSE'))  #should return None
    print(get_scrip_id_from_concisename('NIFTY2481424500CE', 'NSE'))
    print(get_scrip_id_from_fullname('NIFTY 14AUG2024 PE 27400', 'NSE'))
    # print(get_symbol_from_id("16355"))
    # print(get_fullname_from_id("89458"))
    # getMaster()
    # store_csv_to_sqlite_cm()
    # store_csv_to_sqlite_fo()
    # download_store_delete_csv()