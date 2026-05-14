=============================================================================
SCRIPT: DM-32UV Digital Contacts CSV Generator
AUTHOR: Tyler L, callsign KR4DSO
PURPOSE: Use Python to automate the retrieval, merging, and formatting of DMR contact data 
         from RadioID.net and the FCC Universal Licensing System (ULS) for 
         import into DM32 UV CPS radio software.
=============================================================================



=============================================================================
                                    Intro
=============================================================================
This script is divided into 4 parts:
PART 1: Fetch and Filter RadioID.net Data
        Reaches out to RadioID.net and pulls the most recent copy of 'users.csv' and filters it to only show contacts with the Country field of United States and exports to 'US_RADIOID.csv'.
PART 2: Download and Parse FCC ULS Bulk Data
        Downloads the weekly 'l_amat.zip' from the FCC's ULS database. This file is updated weekly on Sunday mornings.
PART 3: Merge RadioID and FCC Data Locally
        Takes the CSVs from RadioID.net and the FCC ULS database and matches each callsign to the first and last name, city, and state of each entry in the RadioID CSV and merges them into a separate 'RADIOID_FCC_MERGED.csv'.
PART 4: Format Data for DM-32UV CPS Import
        Imports the data from the 'RADIOID_FCC_MERGED.csv' and formats to what the DM-32UV CPS is looking for and exports to 'DMR_CONTACTS_IMPORT.csv'.

=============================================================================
                                Troubleshooting
=============================================================================
Some things I did have to do before I could get it to run:
Install "Requests" and "Pandas" using the command "python3 -m pip3 install requests pandas" before you run the script unless you've already installed them previously.
Note that "pip3" was used instead of "pip" as I could not get the import command in the script to run until I specified "pip3." Your environment may be different.

It is noted in the script, but you may need/want to change the output path of the files generated to fit your setup.
