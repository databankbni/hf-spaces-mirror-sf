import pandas as pd
import requests
import zipfile
import io

class CommitmentsOfTraders:
    BASE_URL = "https://www.cftc.gov/files/dea/history/"
    REPORTS = {
        "legacy_fut": "fut_disagg_txt_2024.zip"
    }

    def get_report(self, report_type="legacy_fut"):
        url = self.BASE_URL + self.REPORTS[report_type]
        print("Lade ZIP:", url)

        r = requests.get(url)
        z = zipfile.ZipFile(io.BytesIO(r.content))

        csv_name = z.namelist()[0]
        print("Extrahiere CSV:", csv_name)

        df = pd.read_csv(z.open(csv_name), sep=",", engine="python")
        return df
