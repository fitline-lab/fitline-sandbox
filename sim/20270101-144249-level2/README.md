# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## Ratings

- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to `MAX_STARS`.
- `GET /books?min_rating=N`: only the books rated N or more.
- `GET /books/top`: the `TOP_COUNT` best rated books.
- `rate BOOK_ID STARS`: rate a book (command line).
- `top`: list the `TOP_COUNT` best rated books (command line).

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `page=N`, `tag=WORD` (only the books with that tag, ignoring case).
- `POST /books`: add a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `GET /members?suspended=yes`: only the suspended members.
- `POST /members/suspend`: suspend a member (`{"id", "suspended"}`; `suspended` defaults to true, false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default). A member may have `config.MAX_LOANS` books out at most, and a suspended member borrows nothing.
- `POST /loans/renew`: renew a loan, moving its due day later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `POST /returns`: take a book back (`on` is the day returned, today by default). Answers the loan with `fine`, the cents owed for a late return (`FINE_PER_DAY` for each day late, at most `MAX_FINE`); the member owes it.
- `POST /payments`: pay off part of a member's debt (`{"member_id", "amount"}`, amount in cents).
- `GET /fines`: the members who owe money, the most first.
- `GET /log`: the log entries, newest first. `?kind=books`, `?kind=members` or `?kind=loans` gives only that kind.
- `POST /log/clear`: empty the log; answers how many entries there were.
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out (`{"book_id", "member_id"}`). A member may have `config.MAX_HOLDS` holds at most.
- `POST /holds/cancel`: give up a hold (`{"book_id", "member_id"}`).
- `POST /books/reference`: mark or unmark a book as reference-only.
- `GET /tags`: the tags in use, with how many books have each. A book's tags are the optional `"tags"` list given to `POST /books`.
- `GET /authors`: the authors, each with its number of books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
- `search WORDS...`: list the books whose title or author contains the words, ignoring case.
- `authors`: list the authors and how many books each has.
- `members`: list the members.
- `loans`: list the books that are out.
- `overdue [DATE]`: list the loans past their due day (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day later.
- `add-book TITLE AUTHOR`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay off part of a member's fine (amount in cents).
- `log [KIND]`: show the log, newest first; KIND is `books`, `members` or `loans`.
- `clear-log`: empty the log.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book that is out.
- `references`: list the reference books.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `tags`: list the tags and how many books have each. `add-book` takes `--tag WORD` options after the author.
>
## Tests

    python3 -m unittest discover -s tests -t .

## Changing and removing books

- `POST /books/update`: change a book's `title`, `author` and/or `tags` with `{"id", ...}`. Nothing is changed on an error.
- `POST /books/remove`: remove a book with `{"id"}`. A lent book stays (409).
- `GET /books/removed`: the removed books, the latest removed first; the latest `KEEP_REMOVED` are kept.
- `remove-book ID`: remove a book from the library (command line).
- `rename-book ID TITLE...`: change a book's title (command line).

## Loan history and statistics

- `GET /history`: show loan history, optionally filtered by member or book.
- `GET /stats`: show library loan statistics and popular books.
- `history MEMBER_ID`: show a member's loan history.
- `stats`: show library statistics.
