#include "PythonBridge.h"

#include <cstdlib>

namespace maapcr
{
int run_python_script(const std::string& script, const std::string& args)
{
    const std::string command = "python \"" + script + "\" " + args;
    return std::system(command.c_str());
}
}
