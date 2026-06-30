# HW2 cache simulator - builds an executable named exactly "cacheSim".
# Standard GNU/Linux toolchain (course VM): g++ with C++11, warnings enabled.

CXX      = g++
CXXFLAGS = -std=c++11 -Wall -Wextra -O2
TARGET   = cacheSim
SRC      = cacheSim.cpp

$(TARGET): $(SRC)
	$(CXX) $(CXXFLAGS) -o $(TARGET) $(SRC)

.PHONY: clean
clean:
	rm -f *.o
	rm -f $(TARGET)
