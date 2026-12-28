## Library log

- `GET /log`: show the library log, optionally filtered by kind.
- `POST /log/clear`: clear the library log.
- `log [KIND]`: show the library log.
- `clear-log`: clear the library log.

# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. `?tag=WORD` gives only the books with that tag.
- `POST /books`: add a book, with an optional `"isbn"` and an optional `"tags"` list of words.
- `GET /tags`: the tags in use, each with the number of books that have it.
- `POST /books/reference`: make a book reference-only or lendable again.
- `GET /isbn?isbn=NUMBER`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /loans`: the books that are out.
- `GET /history`: the loans made, latest first, each with `lent` and `returned` (null while out). `?member_id=N` and `?book_id=N` filter; at most HISTORY_LIMIT.
- `GET /stats`: the numbers of books, members, loans out now and returns, and `popular`, the books lent most often.
- `POST /returns` takes an optional `on` (YYYY-MM-DD), the day of the return, today by default.
- `POST /loans`: lend a book. Optional `on` (YYYY-MM-DD) is the day it is lent, today by default. A loan has `lent`, `due` (LOAN_DAYS after) and `renewals`.
- `POST /loans/renew`: renew a loan, moving its due day LOAN_DAYS later (at most MAX_RENEWALS times).
- `GET /loans/overdue`: the loans whose due day is earlier than `?on=DATE` (today by default), earliest due first, each with `days_late`.
- `POST /returns`: take a book back.
- `POST /books/rate`: rate a book, `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `GET /authors`: each author and the number of books, by name.
- `POST /returns` also takes an optional `on` (YYYY-MM-DD), the day of the return, today by default. Its answer has `fine`: FINE_PER_DAY (in cents) for each day after the due day, at most MAX_FINE; the member owes that much more.
- `POST /payments`: take `amount` (a whole number of cents, above 0) off what `member_id` owes; answers the member.
- `GET /fines`: the members who owe more than 0, the most first.
- `GET /books` also takes `q` (title or author contains it), `sort` (`title` or `author`), `available` (`yes` or `no`) and `per_page` (1 to 50).
- `POST /holds`: wait for a book that is out; answers the place in the queue.
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds/cancel`: give up a hold.
- `POST /books/update`: change a book's `"title"`, `"author"` or `"tags"`, given by `"id"`.
- `POST /books/remove`: remove a book from the library; a lent book is refused (409).
- `GET /books/removed`: the removed books, the latest removed first (the last 10 are kept).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available`, `--tag WORD` (only the books with that tag).
- `search WORDS...`: find books whose title or author contains the words.
- `authors`: list the authors and how many books each has.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable again.
- `references`: list the reference books.
- `members`: list the members.
- `history MEMBER_ID`: list a member's loans, latest first, with the day returned or `still out`.
- `stats`: show the number of books, members, loans and returns.
- `loans`: list the books that are out.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `tags`: list the tags in use and how many books have each.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book, with an optional ISBN and any number of tags.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME [--email ADDRESS]`: add a member.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `top`: list the best rated books.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: take AMOUNT (in cents) off what a member owes.
- `overdue [DATE]`: list the overdue loans on DATE (YYYY-MM-DD, today by default).
- `renew BOOK_ID`: renew a loan and print its new due day.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `remove-book ID`: remove a book from the library (a lent book is refused).
- `rename-book ID TITLE...`: change a book's title.

## Tests

    python3 -m unittest discover -s tests -t .
