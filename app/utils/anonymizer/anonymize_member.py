import csv
from faker import Faker
from io import BytesIO, TextIOWrapper

fake = Faker()

# Field: faker method mapping
FIELD_MAP = {
    "SSN": fake.ssn,
    "Last_Name": fake.last_name,
    "First_Name": fake.first_name,
    "Middle_Name": fake.first_name,
    "Birth_Date": lambda: fake.date_of_birth(minimum_age=18, maximum_age=90).strftime("%Y%m%d"),
    "Home_Phone": fake.phone_number,
    "Work_Phone": fake.phone_number,
    "Email_Address": fake.email,
    "Marriage_Date": lambda: fake.date_between(start_date='-30y', end_date='today').strftime("%Y%m%d"),
    "Divorce_Date": lambda: fake.date_between(start_date='-15y', end_date='today').strftime("%Y%m%d"),
}

def anonymize(input_file):
    buffer = BytesIO()
    writer_wrapper = TextIOWrapper(buffer, encoding='utf-8', write_through=True)

    reader = csv.DictReader(
        TextIOWrapper(input_file, encoding='utf-8'),
        delimiter='\t'
    )
    writer = csv.DictWriter(
        writer_wrapper,
        fieldnames=reader.fieldnames,
        delimiter='\t'
    )
    writer.writeheader()

    for row in reader:
        for field, faker_func in FIELD_MAP.items():
            if field in row and row[field].strip():
                try:
                    row[field] = faker_func()
                except Exception:
                    return ""
        writer.writerow(row)

    # Flush and detach so the wrapper no longer closes the buffer
    writer_wrapper.flush()
    writer_wrapper.detach()

    buffer.seek(0)
    return buffer
