"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
ISBN_LENGTHS = (10, 13)

# Members
MAX_NAME_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at a time

# Loans
MAX_LOANS = 3  # books one member may have out at a time
LOAN_DAYS = 14
MAX_RENEWALS = 2
HISTORY_LIMIT = 50  # loans GET /history answers with, the latest
POPULAR_COUNT = 3  # books GET /stats and the popular list name
