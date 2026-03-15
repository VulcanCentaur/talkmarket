from .sources.local_csv import LocalCsvSource

def get_data_source(data_dir, bhavcopy_path):
  return LocalCsvSource(data_dir, bhavcopy_path)
