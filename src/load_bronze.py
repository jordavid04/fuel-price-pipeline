import os
import pandas as pd

def read_csv(path):
    df = pd.read_csv("data/raw/ultimas-4-semanas-gasolina-etanol.csv", sep=";", encoding="utf-8-sig", dtype=str)
    df["source_file"] = os.path.basename(path)
    return df

df = read_csv("data/raw/ultimas-4-semanas-gasolina-etanol.csv")
print(df.shape)