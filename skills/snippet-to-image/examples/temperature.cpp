#include <iostream>
using namespace std;

int main() {
    const double readings[] = {20.0, 23.0, 22.0, 25.0};
    double sum = 0;
    for (int i = 0; i < 4; ++i) {
        sum += readings[i];
    }
    cout << "Average: " << sum / 4 << " C" << endl;
    return 0;
}
