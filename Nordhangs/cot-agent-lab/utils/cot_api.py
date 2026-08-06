from utils.cot_raw import CommitmentsOfTraders

class COTAPI:
    def load(self):
        cot = CommitmentsOfTraders()
        df = cot.get_report("legacy_fut")

        print("📊 Spalten in der geladenen CSV:")
        print(df.columns.tolist())

        return df


