# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains it), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `tag=WORD` (only the books with that tag), `reference=yes|no`, `min_rating=N` (only the books rated N or more).
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `POST /books/rate`: rate a book, `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`{"id", ...}`).
- `POST /books/remove`: remove a book (`{"id"}`). A lent book cannot be removed.
- `GET /books/removed`: the removed books, the latest removed first (the last KEEP_REMOVED only).
- `GET /tags`: each tag in use with the number of books that have it.
- `GET /authors`: each author with the number of books.
- `POST /books/reference`: make a book reference-only (`{"id", "reference"}`), or lendable again with `"reference": false`.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members (`?suspended=yes` for the suspended ones only).
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (optional `on`, the day lent, `YYYY-MM-DD`).
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, today by default).
- `GET /holds?book_id=N`: the queue of holds on a book, first in line first.
- `POST /holds`: put a member on hold for a book that is out (`{"book_id", "member_id"}`).
- `POST /holds/cancel`: cancel a member's hold on a book (`{"book_id", "member_id"}`).
- `POST /returns`: take a book back (optional `"on"`, the day of the return, `YYYY-MM-DD`; the answer has a `"fine"` in cents for a late return).
- `GET /history`: the loans made, the latest first (`?member_id=N` and/or `?book_id=N` filter; the last HISTORY_LIMIT only).
- `GET /stats`: the numbers of books, members, loans out now and returns so far, and the most popular books (`popular`).
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: take part of a member's fine off (`{"member_id", "amount"}`, a whole number of cents).
- `GET /log`: list the newest library log entries.
- `POST /log/clear`: clear the library log.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with that tag).
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `members`: list the members.
- `loans`: list the books that are out.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `top`: list the best rated books.
- `tags`: list each tag in use with the number of books that have it.
- `holds BOOK_ID`: list the holds on a book, first in line first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. Takes any number of `--tag WORD` options.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: remove a book. A lent book cannot be removed.
- `rename-book ID TITLE...`: change a book's title.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the loans past their due day, on DATE (today by default).
- `renew BOOK_ID`: renew a loan, moving its due day LOAN_DAYS later.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `references`: list the reference books.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a reference book lendable.
- `log [KIND]`: show the library log.
- `clear-log`: clear the library log.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `history MEMBER_ID`: list a member's loans, latest first.
- `stats`: show the counts of books, members, loans and returns.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: take part of a member's fine off (AMOUNT in cents).

## Tests

    python3 -m unittest discover -s tests -t .
