import json, re, sqlite3, os  
import pandas as pd


script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, '../scrip_master.db')
csv_filename_cm = os.path.join(script_dir, 'xts_scrip_cm.csv')  #equity scrips
csv_filename_fo = os.path.join(script_dir, 'xts_scrip_fo.csv')  #futures and options scrips


def read_csv(file_path):
    with open(file_path, 'r') as file:
        line = file.readline().strip()
        if line:
            objects = json.loads(line)
        else:
            objects = []
    return objects


def create_table_cm(cursor):
    sql_statement = """
    CREATE TABLE IF NOT EXISTS xts_scrip_data_cm(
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
    """
    cursor.execute(sql_statement)


def create_table_fo(cursor):
    sql_statement = """
        CREATE TABLE IF NOT EXISTS xts_scrip_data_fo(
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
        """
    cursor.execute(sql_statement)


def insert_data_cm(cursor, data):
    """
    Inserts data into the xts_scrip_data table.

    Parameters:
    - cursor: The database cursor.
    - data: A list of tuples, where each tuple contains data for one row in the following order:
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize.
    """
    insert_query = '''
    INSERT INTO xts_scrip_data_cm (
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize,
        c14, symbol, isin, c17, c18, FullName, c20, c21, c22
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    '''
    cursor.executemany(insert_query, data)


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
    insert_query = '''
    INSERT INTO xts_scrip_data_fo (
        ExchangeSegment, ExchangeInstrumentID, InstrumentType, Name, Description, Series,
        NameWithSeries, InstrumentID, PriceBandHigh, PriceBandLow, FreezeQty, TickSize, LotSize,
        UnderlyingInstrumentId, C15, UnderlyingIndexName, ContractExpiration, StrikePrice,
        OptionType, FullName, C21, C22, ConciseName
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    '''
    cursor.executemany(insert_query, data)


def clear_table_cm(cursor):
    cursor.execute('''DELETE FROM xts_scrip_data_cm''')


def clear_table_fo(cursor):
    cursor.execute('''DELETE FROM xts_scrip_data_fo''')


def store_csv_to_sqlite_cm():
    # Read CSV file into a DataFrame
    df = pd.read_csv(csv_filename_cm, sep='|', dtype=str)

    # Connect to SQLite database
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()

    try:
        clear_table_cm(cursor)
    except:
        pass
    # Create table if not exists
    create_table_cm(cursor)

    # Convert DataFrame to list of tuples
    data = df.to_records(index=False)
    data = list(data)

    # Insert data into the SQLite database
    insert_data_cm(cursor, data)

    # Commit changes and close connection
    conn.commit()
    conn.close()


def store_csv_to_sqlite_fo():
    # Read CSV file into a DataFrame
    df = pd.read_csv(csv_filename_fo, sep='|', dtype=str)

    # Connect to SQLite database
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()

    try:
        clear_table_fo(cursor)
    except:
        pass
    # Create table if not exists
    create_table_fo(cursor)

    # Convert DataFrame to list of tuples
    data = df.to_records(index=False)
    data = list(data)

    # Insert data into the SQLite database
    insert_data_fo(cursor, data)

    # Commit changes and close connection
    conn.commit()
    conn.close()


def get_scrip_id_from_isin(isin: str, exchange: str) -> str | None:
    """
    :param isin: ISIN of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(db_filename)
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
    except:
        store_csv_to_sqlite_cm()
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_cm
                     WHERE ExchangeSegment = ? AND isin = ?
                     AND (Series = "EQ" OR Series IN ("A", "B", "X", "T"))
                     AND Name NOT LIKE '%#'""",
            [exchangeCode, isin]
        )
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
    conn = sqlite3.connect(db_filename)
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
    except:
        store_csv_to_sqlite_cm()
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_cm
                     WHERE ExchangeSegment = ? AND symbol = ?
                     AND (Series = "EQ" OR Series IN ("A", "B", "X", "T"))
                     AND Name NOT LIKE '%#'""",
            [exchangeCode, symbol]
        )
    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None


def get_scrip_id_from_concisename(concisename: str, exchange: str) -> str | None:
    """
    :param concisename: Concise name of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(db_filename)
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
                     WHERE ExchangeSegment = ? AND ConciseName = ?
                  """,
            [exchangeCode, concisename]
        )
    except:
        store_csv_to_sqlite_cm()
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_fo
                     WHERE ExchangeSegment = ? AND ConciseName = ?
                  """,
            [exchangeCode, concisename]
        )
    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    else:
        return None

def get_scrip_id_from_fullname(fullname: str, exchange: str) -> str | None:
    """
    :param fullname: Full name of the scrip.
    :param exchange: Exchange of the scrip - "NSE" or "BSE"
    """
    conn = sqlite3.connect(db_filename)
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
    except:
        store_csv_to_sqlite_cm()
        cursor.execute(
            """SELECT ExchangeInstrumentID
                     FROM xts_scrip_data_fo
                     WHERE ExchangeSegment = ? AND FullName = ?
                  """,
            [exchangeCode, fullname]
        )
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
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()

    cursor.execute(
        """SELECT Name
                 FROM xts_scrip_data_cm
                 WHERE ExchangeInstrumentID = ?
              """,
        [id]
    )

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
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()

    cursor.execute(
        """SELECT FullName
                 FROM xts_scrip_data_fo
                 WHERE ExchangeInstrumentID = ?
              """,
        [id]
    )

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
    print(get_scrip_id_from_concisename('NIFTY2471124500CE', 'NSE'))
    print(get_scrip_id_from_fullname('NIFTY 25JUL2024 CE 19100', 'NSE'))
    print(get_symbol_from_id("16355"))
    print(get_fullname_from_id("89458"))