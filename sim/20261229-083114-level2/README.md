# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `GET /books?tag=WORD`: the books with that tag, a page at a time.
- `POST /books`: add a book, optionally with an ISBN and `"tags"` (a list of words).
- `GET /tags`: each tag in use and how many books have it, most used first.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to `MAX_STARS`.
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `POST /returns`: take a book back.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /members?suspended=yes`: only the suspended members.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `books --tag WORD`: list the books with that tag.
- `members`: list the members.
- `rate BOOK_ID STARS`: rate a book, from 1 to `MAX_STARS` stars.
- `top`: list the best rated books.
- `loans`: list the books that are out.
- `tags`: list the tags and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `suspend ID`: suspend a member so they cannot borrow.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.

## Tests

    python3 -m unittest discover -s tests -t .
