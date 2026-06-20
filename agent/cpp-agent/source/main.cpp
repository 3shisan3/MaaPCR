#include <filesystem>
#include <iostream>
#include <string>

#include "MaaAgentServer/MaaAgentServerAPI.h"
#include "MaaFramework/MaaAPI.h"

#include "register_all.h"

int main(int argc, char** argv)
{
    std::filesystem::create_directories("logs");
    std::string log_dir = "logs";
    MaaGlobalSetOption(MaaGlobalOption_LogDir, log_dir.data(), log_dir.size());

    if (argc < 2) {
        std::cerr << "Usage: cpp-agent <identifier>" << std::endl;
        return 1;
    }

    const char* identifier = argv[1];
    std::cout << "MaaPCR cpp-agent starting, identifier=" << identifier << std::endl;

    maapcr::register_all();

    if (!MaaAgentServerStartUp(identifier)) {
        std::cerr << "MaaAgentServerStartUp failed" << std::endl;
        return 1;
    }

    MaaAgentServerJoin();
    MaaAgentServerShutDown();

    std::cout << "MaaPCR cpp-agent shutdown" << std::endl;
    return 0;
}
