# shelf

shelf is a small home library. It keeps books, members and loans. It has a
JSON HTTP interface and a command line. It uses the Python 3 standard library
only, so there is nothing to install.

## Data

- A **book** has an id, a title and an author.
- A **member** has an id and a name.
- A **loan** says which member has which book. A book is out to one member at
  most.

Data lives in memory while the program runs. Ids are numbers from 1.

## HTTP interface

Start it with `python3 -m shelf.server`. Every answer is JSON. An error is
`{"error": "<message>"}`. An unknown path answers 404. A route's path is
matched exactly; values come in the query (GET) or in the JSON body (POST).
The handlers can be called without a network:
`server.dispatch(method, target, body)` returns `(status, data)`.

- `GET /books`: `[{"id", "title", "author"}]`, `config.PAGE_SIZE` at a time
  (`?page=2` is the second page).
- `POST /books` with `{"title", "author"}`: 201 and the book. 400
  `title and author are needed`, or `the title is too long`.
- `GET /members`: `[{"id", "name"}]`.
- `POST /members` with `{"name"}`: 201 and the member. 400 `name is needed`,
  or `the name is too long`.
- `GET /loans`: `[{"book_id", "member_id"}]`, the books that are out now.
- `POST /loans` with `{"book_id", "member_id"}`: 201 and the loan. 400
  `book_id and member_id are needed`, 404 `no such book` or `no such member`,
  409 `the book is out`.
- `POST /returns` with `{"book_id"}`: 200 and the loan that ended. 400
  `book_id is needed`, 404 `the book is not out`.

## Command line

`python3 -m shelf.cli <command>`, or `cli.main(argv, out)`, which returns the
exit code. With no command, or an unknown one, it prints the commands and their
help and returns 2.

- `books`: `<id>  <title>, by <author>`, one line each.
- `members`: `<id>  <name>`, one line each.
- `loans`: `book <book id> is out to member <member id>`, one line each.
- `add-book TITLE AUTHOR`: `added book <id>`, or `not added: <why>` and 1.
- `add-member NAME...`: `added member <id>`, or `not added: <why>` and 1.

## Code

- `shelf/models.py`: the data classes and the in-memory stores. Every store is
  in `STORES`, and `reset()` empties them all.
- `shelf/routes.py`: the HTTP handlers and the route table, `ROUTES`.
- `shelf/cli.py`: the command line and its command table, `COMMANDS`.
- `shelf/config.py`: the settings, one part per area. Code reads a setting when
  it needs it (`config.NAME`), so a test can change it.
- `README.md` lists the routes and the commands. `CHANGELOG.md` has one line
  for each change that is not released yet, under `Unreleased`.
- `tests/`: the tests, with `unittest`. Each change adds its own test file.

Run the tests with `python3 -m unittest discover -s tests -t .`.

Other people add features to this code at the same time as you. An object in an
answer may get more fields than the ones your task names, and a line that a
command prints may get more marks. So a test must not expect an object to have
only those fields, and must check a line only for a thing that no other feature
has marked.
