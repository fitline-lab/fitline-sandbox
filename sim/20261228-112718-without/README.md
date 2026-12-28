# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author
  contains TEXT, ignoring case), `sort=title|author`, `available=yes|no`,
  `tag=WORD` (only the books with that tag, ignoring case), `per_page=N` (1 to 50).
  Each book has `available`.
- `POST /books`: add a book, with an optional `"tags"` list of words.
- `POST /books/update`: change the `title`, `author` and/or `tags` of a book, by `id`.
- `POST /books/remove`: remove a book, by `id`. A book that is out cannot be removed.
- `GET /books/removed`: the books removed, the latest removed first (the last `KEEP_REMOVED` are kept).
- `POST /books/rate`: rate a book, `{"id", "stars"}`, with a whole number of stars from 1 to `config.MAX_STARS`.
- `GET /books/top`: the `config.TOP_COUNT` best rated books, highest rating first.
- `GET /books?min_rating=N`: only the books rated `N` or more (`N` from 1 to `config.MAX_STARS`).
- `GET /tags`: the tags in use, with the number of books that have each.
- `GET /authors`: each author and the number of books.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, YYYY-MM-DD, today by default).
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue?on=DATE`: the loans due before `DATE` (today by default), with `days_late`.
- `POST /returns`: take a book back, optionally recording damage (`on` is the day returned, YYYY-MM-DD, today by default).
- `GET /history`: list recent loans, optionally filtered by `member_id` or `book_id`.
- `GET /stats`: show library loan statistics and popular books.
  The answer has `fine`, the late fine in cents, which the member owes.
- `POST /payments`: pay part of a member's fines, with `{"member_id", "amount"}` (whole cents).
- `GET /fines`: the members who owe money, the most first.
- `POST /books/reference`: make a book a reference book, or make it lendable again.
- `POST /books/repair`: repair a damaged book.
- `GET /books/damaged`: list damaged books.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `POST /holds`: wait for a book that is out (or already waited for).
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds/cancel`: cancel a member's hold on a book.
- `GET /log`: the log entries, newest first. Query: `kind=books|members|loans`.
- `POST /log/clear`: empty the log; answers how many entries it had.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books [--sort title|author] [--available]`: list the books. A lent book
  ends with ` (out)`.
- `search WORDS...`: list the books whose title or author has the words.
- `authors`: list the authors and their number of books.
- `members`: list the members.
- `loans`: list the books that are out.
- `history MEMBER_ID`: list a member's loan history.
- `stats`: print library loan statistics.
- `tags`: list the tags in use, with the number of books that have each.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book. Add `--tag WORD` after the author, once per tag.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: remove a book that is in.
- `rename-book ID TITLE...`: change the title of a book.
- `add-member NAME [--email ADDRESS]`: add a member.
- `reference ID`: keep a book in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `rate BOOK_ID STARS`: rate a book.
- `top`: list the best rated books.
- `overdue [DATE]`: list the loans due before `DATE` (today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `suspend ID`: suspend a member.
- `unsuspend ID`: end a member's suspension.
- `suspended`: list the suspended members.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines and print what is left.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on the hold queue for a book.
- `log [books|members|loans]`: show the log, newest first.
- `clear-log`: empty the log.

## Tests

    python3 -m unittest discover -s tests -t .
