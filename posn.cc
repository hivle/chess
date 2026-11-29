#include "posn.h"
#include <ostream>
#include <stdexcept>

posn::posn(int r, int c) : row(r), col(c) {}

posn::posn(const std::string& sq) {
    if (sq.length() != 2 || sq[0] < 'a' || sq[0] > 'h' || sq[1] < '1' || sq[1] > '8')
        throw std::invalid_argument("invalid square \"" + sq + "\", must be between a1 and h8");
    row = '8' - sq[1];
    col = sq[0] - 'a';
}

std::string posn::name() const {
    if (!valid()) return "??";
    return std::string{static_cast<char>('a' + col), static_cast<char>('8' - row)};
}

posn posn::goDir(Direction d) const {
    return posn(row + d / 3 - 1, col + d % 3 - 1);
}

std::ostream& operator<<(std::ostream& out, const posn& p) {
    return out << p.name();
}
