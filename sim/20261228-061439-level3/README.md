# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author
  contains TEXT), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50).
  `?min_rating=N` gives only the books rated N or more.
- `POST /books`: add a book.
- `POST /books/rate`: rate a book, `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books (`config.TOP_COUNT`, highest first).
- `GET /authors`: each author and the number of books by them.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: move a loan's due day later (`book_id`).
- `GET /loans/overdue`: the overdue loans, `?on=DATE` (today by default).
- `POST /returns`: take a book back.
- `POST /members/suspend`: suspend a member (`suspended` false ends it).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the top rated books.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `overdue [DATE]`: list the overdue loans (today by default).
- `renew BOOK_ID`: move a loan's due day later.

## Tests

    python3 -m unittest discover -s tests -t .
