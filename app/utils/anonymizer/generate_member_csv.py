import csv

# Raw data, tab-separated
raw_data = """Subscriber_ID	Member_Seq	SSN	Alternate_ID	Last_Name	First_Name	Middle_Name	Suffix	Relationship	Birth_Date	Date_Of_Death	Sex	Marital_Status	Ethnicity_Code	Address	Address2	City	State	Zip_Code	County_Code	Country_ID	Home_Phone	Work_Phone	Email_Address	Height	Weight	Date_Enrolled	Disenroll_Date	Disenroll_Reason	Paid_Through	VBAGateway_Registration_Code	Occupation_ID	Occupation_Hire_Date	Pay_Rate	Pay_Rate_Frequency	Marriage_Date	Divorce_Date	Status	Last_Update_Date	Salutation	Adult_Dependent	Adult_Dependent_End	Attn	Home_Country_Code	Work_Country_Code	Cell_Country_Code	Region_Code	Latitude	Longitude	Ethnicity_Description
000083495	01	245377323		Smith	Alice			01	19820208		M			2601 Pembroke Rd	Apt 7	Gastonia	NC	28054			9804484777		random-email@gmail.com			20240701				00008349501										N									
000524409	01	510803807		Gump	Bubba	Bartholomew		01	19751003		F	M		716 John Street	P.O. Box 41	Tipton	KS	67485			7853464395	7853737121	me@bubbagump.com			20240101				00052440901										N									
"""

# Convert to rows
lines = raw_data.strip().split("\n")
rows = [line.split("\t") for line in lines]

# Write to CSV (tab-delimited)
with open("member.csv", "w", newline="", encoding="utf-8") as csvfile:
    writer = csv.writer(csvfile, delimiter="\t")
    writer.writerows(rows)

print("[✅] CSV file 'member.csv' generated successfully.")
