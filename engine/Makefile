CXX = g++
CXXFLAGS = -std=c++17 -Wall -Wextra -Wshadow -O2
LDFLAGS =

# make WERROR=1    -> treat every warning as an error (CI uses this)
ifdef WERROR
    CXXFLAGS += -Werror
endif
# make SANITIZE=1  -> debug build that stops on memory errors and undefined behavior
#                     (Linux/macOS; MinGW on Windows doesn't support it). Run `make clean` first.
ifdef SANITIZE
    CXXFLAGS += -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer
    LDFLAGS += -fsanitize=address,undefined
endif

CORE_SRC = chess.cc posn.cc
CORE_OBJ = $(CORE_SRC:.cc=.o)
HEADERS = chess.h posn.h

# GUI: native Win32 window on Windows, X11 window elsewhere
ifeq ($(OS),Windows_NT)
    GUI_SRC = gui_win.cc
    GUI_LIBS = -lgdi32 -mwindows
else
    GUI_SRC = gui.cc
    GUI_LIBS = -lX11
endif

# Default: build both CLI and GUI
all: chess chess-gui

# CLI version
chess: $(CORE_OBJ) main.o
	$(CXX) $(CXXFLAGS) -o $@ $^ $(LDFLAGS)

# GUI version (Win32 on Windows, X11 on Linux)
chess-gui: $(CORE_OBJ) $(GUI_SRC:.cc=.o)
	$(CXX) $(CXXFLAGS) -o $@ $^ $(GUI_LIBS) $(LDFLAGS)

# Build only CLI
cli: chess

# Build only GUI
gui: chess-gui

# Engine tests: known games, rules, FEN, and perft move counts
tests: $(CORE_OBJ) tests.o
	$(CXX) $(CXXFLAGS) -o $@ $^ $(LDFLAGS)

test: tests
	./tests

%.o: %.cc $(HEADERS)
	$(CXX) $(CXXFLAGS) -c $< -o $@

clean:
	rm -f chess chess-gui tests *.o

.PHONY: all cli gui test clean
