# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query values: `q=TEXT` (title or author contains TEXT, ignoring case), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50, default `PAGE_SIZE`). Each book has `available`.
- `GET /authors`: the authors, by name ignoring case, with their number of books.
- `GET /log`: the log, newest first, `[{"number", "what"}]`. `kind=books|members|loans` gives only that kind (loans: lent and came back). Only the newest `LOG_LIMIT` entries are kept.
- `POST /log/clear`: empty the log, answering `{"cleared": N}`. Numbers go on.
- `POST /books`: add a book.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a book.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `POST /members/suspend`: suspend a member, `{"id", "suspended"}`; `"suspended": false` ends the suspension.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, YYYY-MM-DD, default today).
- `POST /loans/renew`: renew a loan, moving its due day `LOAN_DAYS` later.
- `GET /loans/overdue`: the loans past their due day (`?on=DATE`, default today).
- `GET /history`: the loans made, the latest first, at most `config.HISTORY_LIMIT` (`?member_id=N`, `?book_id=N` filter them). `returned` is null while the book is out.
- `GET /stats`: the numbers of books, members, loans out now and returns, and `popular`, the `config.POPULAR_COUNT` books lent most often.
- `POST /returns`: take a book back (`on` is the day returned, YYYY-MM-DD, default today). The answer has `fine`, the late fine in cents (`config.FINE_PER_DAY` for each day after the due day, at most `config.MAX_FINE`), and the member owes it.
- `POST /payments`: pay part of a member's fines, `{"member_id", "amount"}` with amount in cents.
- `GET /fines`: the members who owe more than 0, the most first.
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds`: wait for a book that is out, `{"book_id", "member_id"}`.
- `POST /holds/cancel`: stop waiting for a book, `{"book_id", "member_id"}`.
- `POST /books/rate`: rate a book, `{"id", "stars"}` with stars from 1 to 5.
- `GET /books/top`: the best rated books (`config.TOP_COUNT` of them).
- `GET /books?min_rating=N`: only the books rated N stars or more.
- `POST /books/update`: change a book, `{"id"}` and any of `"title"`, `"author"`, `"tags"`.
- `POST /books/remove`: remove a book, `{"id"}`; a lent book is not removed (409).
- `GET /books/removed`: the removed books, the latest removed first (`config.KEEP_REMOVED` of them).

## Commands

Run `python3 -m shelf.cli <command>`.

- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `books`: list the books. Options: `--sort title|author`, `--available` (only books not lent). A lent book ends with ` (out)`.
- `search WORDS...`: find books whose title or author contains the words, or print `no books found`.
- `authors`: list the authors with their number of books.
- `log [books|members|loans]`: list the log, newest first, as `NUMBER  WHAT`, optionally only one kind.
- `clear-log`: empty the log.
- `members`: list the members.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `remove-book ID`: remove a book that is not out.
- `rename-book ID TITLE...`: change the title of a book.
- `loans`: list the books that are out.
- `overdue [DATE]`: list the overdue loans (DATE is YYYY-MM-DD, default today).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `email MEMBER_ID ADDRESS`: set a member's email address.

- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `history MEMBER_ID`: list the loans a member made, latest first, with `still out` or `returned DAY`.
- `stats`: print the numbers of books, members, loans and returns.
- `fines`: list the members who owe fines, the most first, or print `no fines`.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines (AMOUNT in cents), printing what is left.
- `holds BOOK_ID`: list the holds on a book.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.

## Tests

    python3 -m unittest discover -s tests -t .

## Reference books

- `POST /books/reference`: make a book a reference book or make it lendable.

## Book tags

- `GET /books?tag=WORD`: only the books with that tag, ignoring case.
- `GET /tags`: the tags in use, with the number of books that have each, most used first.
- `POST /books`: add a book, with an optional `"tags"` list of words.
- `books`: use `--tag WORD` to list only tagged books; tags appear in square brackets.
- `tags`: list the tags with the number of books that have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...`: add a book, with an optional ISBN and any number of tags.
