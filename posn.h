#ifndef POSN_H
#define POSN_H

#include <iosfwd>
#include <string>

// The 8 compass directions plus "stay". The order is chosen so that
// row step = d / 3 - 1 and column step = d % 3 - 1.
enum Direction {
    upleft,
    up,
    upright,
    left,
    stay,
    right,
    downleft,
    down,
    downright
};

// A square on the board. Row 0 is rank 8 (the top, Black's side); column 0 is file a.
// A posn can point off the board, e.g. after stepping past an edge: check valid().
class posn {
    int row, col;
public:
    posn(int r, int c);
    explicit posn(const std::string& square);  // "e2" -> row 6, col 4; throws std::invalid_argument

    int getRow() const { return row; }
    int getCol() const { return col; }
    bool valid() const { return row >= 0 && row < 8 && col >= 0 && col < 8; }

    bool operator==(const posn& other) const { return row == other.row && col == other.col; }
    bool operator!=(const posn& other) const { return !(*this == other); }

    std::string name() const;      // "e2", or "??" if off the board
    posn goDir(Direction d) const; // one step in a direction (may leave the board)

    friend std::ostream& operator<<(std::ostream&, const posn&);
};

#endif
