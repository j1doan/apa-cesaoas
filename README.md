# CESA Annual Report Uploader (Simple Guide)

This tool reads rows from a CSV file and enters them into CESA Annual Reports using the **Add Activity** form. Assume that APA still uses Salesforce for backend.

Use this script:

- `upload_annual_reports.py`

## 1) CSV format required

Assuming your CSV is called `Book1.csv`:

Your CSV should include these columns (Row 1 *(i.e., column names)* must be exact if you do not want to modify the script):

- Organization
- Program Title
- Credits
- Start Date
- End Date
- Total *(ignored by script)*
- #Psy
- \# Non-Psy

## 2) One-time setup

1. Install [Python](https://www.python.org/downloads/)
2. Open your console (command prompt)
3. Type each line and press `ENTER` after each line

```bash
pip install -r requirements.txt
```

```bash
python -m playwright install chromium
```

## 3) Run upload

**IMPORTANT:** In `upload_annual_reports.py` change `URL_DEFAULT` every year. Example:


*2026:*
```
URL_DEFAULT = "https://cesaoas.apa.org/cesaAnnualReport?id=2026cesaAPAreport"
```

*2027:*
```
URL_DEFAULT = "https://cesaoas.apa.org/cesaAnnualReport?id=2027cesaAPAreport"
```

Then run this command in your console

```bash
python upload_annual_reports.py --csv Book1.csv
```

What to do when browser opens:

1. Log in to CESA.
2. Open the **Annual Reports** tab.
3. Wait — script will detect **Add Activity**, then start entering rows and saving.

## 4) If it stops mid-file

Resume from a specific row number:

```bash
python upload_annual_reports.py --csv Book1.csv --start-row 67
```

## 5) Data rules built in

- Activity Format is always set to **Workshop**.
- Intended Audience:
	- IF `Organization = University of California San Diego, Center for Mindfulness` 
    	- THEN **Internal-only**
	- ELSE **External-only** 

## 6) To upload attachments only

Make sure the folder containing the attachments (e.g., promotional materials) in the same directory:

```bash
python upload_annual_reports.py --csv Book1.csv --attachments-only --pdf-dir UCSD_CFM_Promotional_Materials
```

## 6) Useful options

- `--start-row` continue from a specific row (1-based)
- `--default-criterion` choose `D.1.1`, `D.1.2`, or `D.1.3` (default `D.1.1`)
- `--attachments-only --pdf-dir` choose the folder containing the promotional materials
- `--slow-ms` browser speed (higher = slower)

## 7) Keep these files

If you only need browser form automation, keep:

- `upload_annual_reports.py`
- `requirements.txt`
- `data.csv` (or your renamed CSV)
- `README.md` <- This is the file you are reading