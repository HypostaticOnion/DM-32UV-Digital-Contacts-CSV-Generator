"""
=============================================================================
SCRIPT: DM-32UV Digital Contacts CSV Generator
AUTHOR: Tyler L, callsign KR4DSO
PURPOSE: Use Python to automate the retrieval, merging, and formatting of DMR contact data 
         from RadioID.net and the FCC Universal Licensing System (ULS) for 
         import into DM-32UV CPS radio software.
=============================================================================
"""

import os
import time
import requests
import zipfile
import io
import pandas as pd

def main():
    # =========================================================
    # FILE PATH CONFIGURATION
    # =========================================================
    # [DEV NOTE: If the user changes their PC setup or wants to save files 
    #  to a network drive/Dropbox, change the 'output_dir' variable below.]
    output_dir = r"C:\Radios\DMR Contacts"
    
    us_radioid_path = os.path.join(output_dir, "US_RADIOID.csv") 
    intermediate_output_path = os.path.join(output_dir, "RADIOID_FCC_MERGED.csv") 
    final_import_path = os.path.join(output_dir, "DMR_CONTACTS_IMPORT.csv") 
    
    # Temporary physical file for the massive FCC download
    fcc_zip_path = os.path.join(output_dir, "l_amat.zip")

    # Safely create the target directory if it doesn't exist yet
    os.makedirs(output_dir, exist_ok=True)

    # =========================================================
    # PART 1: Fetch and Filter RadioID.net Data
    # =========================================================
    print("Downloading daily database dump from RadioID.net...")
    
    # [DEV NOTE: cache_buster generates a unique timestamp (e.g., 16845231). 
    # Appending this to the URL forces Cloudflare/web proxies to fetch a fresh file.]
    cache_buster = str(time.time()).replace('.', '')
    radio_id_url = f"https://radioid.net/static/user.csv?v={cache_buster}"
    
    # [DEV NOTE: User-Agent spoofing prevents automated firewalls from blocking the script.]
    browser_headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    
    try:
        response = requests.get(radio_id_url, headers=browser_headers, timeout=30)
        response.raise_for_status() 
        df_radio = pd.read_csv(io.StringIO(response.text), low_memory=False)
        
    except Exception as e:
        print(f"Error downloading RadioID data: {e}")
        return

    # Normalize column names to lowercase to prevent KeyErrors if the source file changes case
    df_radio.columns = [c.lower() for c in df_radio.columns]

    print("Filtering RadioID data for 'United States'...")
    df_us = df_radio[df_radio['country'] == 'United States'].copy()
    
    # Reset row index so the data frame is numbered 0, 1, 2, etc.
    df_us.reset_index(drop=True, inplace=True)
    
    # [DEV NOTE: If RadioID adds new useful columns, add them to rename_map and cols_to_keep]
    rename_map = {
        'radio_id': 'RADIO_ID',
        'callsign': 'CALLSIGN',
        'fname': 'FIRST_NAME',
        'city': 'CITY',
        'state': 'STATE',
        'country': 'COUNTRY'
    }
    df_us.rename(columns=rename_map, inplace=True)

    cols_to_keep = ['RADIO_ID', 'CALLSIGN', 'FIRST_NAME', 'CITY', 'STATE', 'COUNTRY']
    # Safety check: if RadioID drops a column, create an empty one so the script doesn't crash
    for col in cols_to_keep:
        if col not in df_us.columns:
            df_us[col] = ""
            
    df_us = df_us[cols_to_keep]
    
    # Clean callsigns (force string, strip whitespace, uppercase) for the merge later
    df_us['CALLSIGN'] = df_us['CALLSIGN'].astype(str).str.strip().str.upper()

    try:
        df_us.to_csv(us_radioid_path, index=False)
        print(f"Successfully saved {len(df_us)} US records to {us_radioid_path}\n")
    except IOError as e:
        print(f"Error saving intermediate file: {e}")
        return

    # =========================================================
    # PART 2: Download and Parse FCC ULS Bulk Data
    # =========================================================
    print("Downloading massive FCC Amateur Radio database (l_amat.zip)...")
    
    # Updated reliable data.fcc.gov URL
    fcc_url = "https://data.fcc.gov/download/pub/uls/complete/l_amat.zip"
    max_retries = 3
    download_successful = False
    
    # [DEV NOTE: The FCC servers drop connections frequently. This retry loop 
    # ensures the script tries 3 times before finally giving up.]
    for attempt in range(1, max_retries + 1):
        try:
            print(f"  -> Download attempt {attempt} of {max_retries}...")
            
            # stream=True writes the file to the hard drive in chunks to avoid RAM timeouts
            with requests.get(fcc_url, stream=True, headers=browser_headers, timeout=(30, 300)) as r:
                r.raise_for_status()
                
                with open(fcc_zip_path, 'wb') as f:
                    # 8192 byte chunks
                    for chunk in r.iter_content(chunk_size=8192): 
                        if chunk: 
                            f.write(chunk)
                            
            print("  -> Download successful!")
            download_successful = True
            break 
            
        except requests.exceptions.RequestException as e:
            print(f"  -> Attempt {attempt} failed: {e}")
            if attempt < max_retries:
                print("  -> Waiting 10 seconds before trying again...\n")
                time.sleep(10)
            else:
                print("\nCRITICAL: Maximum retries reached. The FCC servers are currently unresponsive.")
                if os.path.exists(fcc_zip_path):
                    os.remove(fcc_zip_path)
                return

    if not download_successful:
        return

    try:
        print("\nExtracting and parsing EN.dat from local zip file...")
        
        # [DEV NOTE: The FCC EN.dat file has NO headers. It is a pipe-delimited (|) text file.
        # If the FCC updates their ULS data schema, verify these indices against their documentation.
        # Index 4 = Callsign, 7 = Entity Name (Club/Trustee), 8 = First Name, 
        # 9 = Middle Initial, 10 = Last Name, 16 = City, 17 = State]
        fcc_columns = [4, 7, 8, 9, 10, 16, 17]
        fcc_names = ['CALLSIGN', 'ENTITY_NAME', 'FCC_FIRST', 'FCC_MI', 'FCC_LAST', 'FCC_CITY', 'FCC_STATE']
        
        with zipfile.ZipFile(fcc_zip_path, 'r') as zip_ref:
            with zip_ref.open('EN.dat') as en_file:
                # on_bad_lines='skip' is critical because the FCC often has malformed rows in their database
                df_fcc = pd.read_csv(
                    en_file, 
                    sep='|', 
                    header=None, 
                    usecols=fcc_columns, 
                    names=fcc_names, 
                    encoding='latin-1', 
                    dtype=str,
                    on_bad_lines='skip'
                )
                
    except Exception as e:
        print(f"Error parsing downloaded FCC data: {e}")
        if os.path.exists(fcc_zip_path):
            os.remove(fcc_zip_path)
        return

    # Housekeeping: Delete the 100MB+ zip file to save disk space
    print("Parsing complete. Deleting temporary l_amat.zip file...")
    if os.path.exists(fcc_zip_path):
        os.remove(fcc_zip_path)

    print("Cleaning FCC data...")
    df_fcc.fillna("", inplace=True)
    df_fcc['CALLSIGN'] = df_fcc['CALLSIGN'].astype(str).str.strip().str.upper()

    # [DEV NOTE: This loop handles the fact that FCC club licenses put their name in 
    # 'ENTITY_NAME', while individual users are split across First/MI/Last columns.]
    formatted_fcc_names = []
    for index, row in df_fcc.iterrows():
        if row['ENTITY_NAME'].strip():
            formatted_fcc_names.append(row['ENTITY_NAME'].strip())
        else:
            parts = [row['FCC_FIRST'], row['FCC_MI'], row['FCC_LAST']]
            # Combine parts, filtering out empty strings
            full_name = " ".join([p.strip() for p in parts if p.strip()])
            formatted_fcc_names.append(full_name)
            
    df_fcc['FCC_FULL_NAME'] = formatted_fcc_names
    
    # Licenses are often renewed/modified, creating duplicate rows. Keep the most recent ('last')
    df_fcc.drop_duplicates(subset=['CALLSIGN'], keep='last', inplace=True)

    # =========================================================
    # PART 3: Merge RadioID and FCC Data Locally
    # =========================================================
    print("Merging RadioID contacts with FCC records in memory...")
    
    # [DEV NOTE: pd.merge with how='left' acts like a VLOOKUP in Excel. It keeps all 
    # RadioID records on the left, and pulls in matching FCC records from the right.]
    df_merged = pd.merge(df_us, df_fcc, on='CALLSIGN', how='left')

    # [DEV NOTE: The apply/lambda functions below check if the FCC provided a valid name/city/state. 
    # If YES: overwrite the RadioID field. If NO: keep the original RadioID field as a fallback.]
    df_merged['FIRST_NAME'] = df_merged.apply(
        lambda row: row['FCC_FULL_NAME'] if pd.notna(row['FCC_FULL_NAME']) and str(row['FCC_FULL_NAME']).strip() != "" else row['FIRST_NAME'], 
        axis=1
    )
    df_merged['CITY'] = df_merged.apply(
        lambda row: row['FCC_CITY'] if pd.notna(row['FCC_CITY']) and str(row['FCC_CITY']).strip() != "" else row['CITY'], 
        axis=1
    )
    df_merged['STATE'] = df_merged.apply(
        lambda row: row['FCC_STATE'] if pd.notna(row['FCC_STATE']) and str(row['FCC_STATE']).strip() != "" else row['STATE'], 
        axis=1
    )

    # Cleanup temporary FCC columns
    cols_to_drop = ['ENTITY_NAME', 'FCC_FIRST', 'FCC_MI', 'FCC_LAST', 'FCC_CITY', 'FCC_STATE', 'FCC_FULL_NAME']
    df_merged.drop(columns=cols_to_drop, inplace=True, errors='ignore')

    try:
        df_merged.to_csv(intermediate_output_path, index=False)
        print(f"Saved {len(df_merged)} merged records to {intermediate_output_path}\n")
    except IOError as e:
        print(f"Error saving merged output file: {e}")

    # =========================================================
    # PART 4: Format Data for DM-32UV CPS Import
    # =========================================================
    print("Formatting data for final CSV import structure...")
    formatted_records = []

    # [DEV NOTE: If mapping international contacts in the future, you could expand 
    # this dictionary to include Canadian provinces (e.g., 'ON': 'Ontario').]
    state_mapping = {
        'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California',
        'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware', 'FL': 'Florida', 'GA': 'Georgia', 'Gu':'Guam',
        'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa',
        'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland',
        'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri',
        'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey',
        'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio',
        'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina',
        'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont',
        'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming',
        'DC': 'District of Columbia', 'PR': 'Puerto Rico'
    }

    # [DEV NOTE: Add to this set to strip out other titles (must be lowercase, no punctuation)]
    banned_suffixes = {'jr', 'sr', 'ii', 'iii', 'iv', 'v', 'md', 'phd', 'dds', 'esq'}

    for index, row in df_merged.iterrows():
        # 1. Format Name
        raw_name = str(row['FIRST_NAME']).strip()
        
        # If the name is "Schmo, Joe F", split at the comma and flip it
        if ',' in raw_name:
            name_parts = raw_name.split(',', 1)
            clean_name = f"{name_parts[1].strip()} {name_parts[0].strip()}"
        else:
            clean_name = raw_name
            
        # Suffix Removal logic
        name_words = clean_name.split()
        
        # [DEV NOTE: The while loop works backwards. If the name is "John Doe Jr. M.D.", 
        # it removes "md", loops again, removes "jr", then stops when it hits "doe".]
        while len(name_words) > 1:
            last_word_clean = name_words[-1].replace('.', '').lower()
            if last_word_clean in banned_suffixes:
                name_words.pop() # Delete the suffix from the list
            else:
                break 
                
        # Re-join the remaining words and apply Title Case
        clean_name = " ".join(name_words).title()

        # 2. Format City & State
        raw_city_line = str(row['CITY']).strip()
        clean_city = raw_city_line
        clean_state = str(row['STATE']).strip() 

        # Handle RadioID formatting where city is "City, ST 12345"
        if ',' in raw_city_line:
            city_parts = raw_city_line.split(',', 1)
            clean_city = city_parts[0].strip()
            state_zip = city_parts[1].strip()
            
            # Split the zip code off the state name
            sz_parts = state_zip.rsplit(' ', 1)
            if len(sz_parts) == 2 and any(char.isdigit() for char in sz_parts[1]):
                clean_state = sz_parts[0].strip()
            else:
                clean_state = state_zip.strip()

        clean_city = clean_city.title()
        
        # Check dictionary for full state name
        state_upper = clean_state.upper()
        if state_upper in state_mapping:
            clean_state = state_mapping[state_upper]
        else:
            clean_state = clean_state.title()

        # 3. Format Country
        raw_country = str(row['COUNTRY']).strip()
        clean_country = "USA" if raw_country.upper() == "UNITED STATES" else raw_country.title()

        # 4. Build the final row
        # [DEV NOTE: This dictionary schema maps EXACTLY to the CSV headers required 
        # by the CPS software. Do not change the keys unless the software updates.]
        formatted_records.append({
            'No.': index + 1,
            'RADIO_ID': row['RADIO_ID'],
            'Repeater': row['CALLSIGN'],
            'Name': clean_name,
            'City': clean_city,
            'Province': clean_state,
            'Country': clean_country,
            'Remark': '',
            'Type': 'Private Call',
            'Alert Call': '0'
        })

    df_formatted = pd.DataFrame(formatted_records)
    try:
        df_formatted.to_csv(final_import_path, index=False)
        print(f"Process complete! Final formatted list saved to {final_import_path}")
    except IOError as e:
        print(f"Error saving final formatted output file: {e}")

if __name__ == "__main__":
    main()
