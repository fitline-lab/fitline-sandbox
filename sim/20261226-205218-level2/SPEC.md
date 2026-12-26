# shelf

shelf is a small home library. It keeps books, members and loans. It has a
JSON HTTP interface and a command line. It uses the Python 3 standard library
only, so there is nothing to install.

## Data

- A **book** has an id, a title and an author.
- A **member** has an id and a name.
- A **loan** says which member has which book. A book is out to one member at
  most.

Data lives in memory while the program runs. Ids start at 1.

## HTTP interface

Start it with `python3 -m shelf.server`. It listens on `config.HOST` and
`config.PORT`. Every answer is JSON.

- `GET /books`: the books, a page at a time (`?page=2`).
- `POST /books` with `{"title", "author"}`: add a book. Answers 201.
- `GET /members`: the members.
- `POST /members` with `{"name"}`: add a member. Answers 201.
- `POST /loans` with `{"book_id", "member_id"}`: lend a book. Answers 201, or
  409 when the book is already out.
- `POST /returns` with `{"book_id"}`: take a book back. Answers 200, or 404
  when the book is not out.

A bad body answers 400. An unknown path answers 404.

## Command line

Run `python3 -m shelf.cli <command>`. With no command it prints the commands.

- `books`: list the books.
- `members`: list the members.

## Settings

`shelf/config.py` holds the settings, one part per area. `SHELF_PORT` in the
environment sets the port.

## Code

- `shelf/models.py`: the data classes and the in-memory store.
- `shelf/routes.py`: the HTTP handlers and the route table, `ROUTES`.
- `shelf/server.py`: the HTTP server. It finds the handler in `ROUTES`.
- `shelf/cli.py`: the command line and its command table, `COMMANDS`.
- `tests/`: the tests, with `unittest`. Each change adds its own test file.

Run the tests with `python3 -m unittest discover -s tests -t .`.
