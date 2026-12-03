#include <windows.h>
#include <wincrypt.h>
#include <cctype>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>
#include <cstdlib>
#include <filesystem>
#include <limits>

#ifndef CRYPT_STRING_BASE64
#define CRYPT_STRING_BASE64 0x00000001
#endif
#ifndef CRYPT_STRING_NOCRLF
#define CRYPT_STRING_NOCRLF 0x40000000
#endif

#define CM_STR_HELPER(x) #x
#define CM_STR(x) CM_STR_HELPER(x)
#ifdef BAKED_DEV_KEY_HASH
static const std::string EFFECTIVE_BAKED_HASH = CM_STR(BAKED_DEV_KEY_HASH);
#else
static const std::string EFFECTIVE_BAKED_HASH = "";
#endif

static const std::string ENTROPY_SALT = "CheatingMommy::Credentials::v2";
static const std::string MAGIC_HEADER = "ENC:v1:";

std::string b64_encode(const BYTE* data, DWORD len) {
    if (!data || len == 0) return "";
    DWORD out_len = 0;
    if (!CryptBinaryToStringA(data, len, CRYPT_STRING_BASE64 | CRYPT_STRING_NOCRLF, nullptr, &out_len)) {
        return "";
    }
    std::string out(out_len, '\0');
    if (!CryptBinaryToStringA(data, len, CRYPT_STRING_BASE64 | CRYPT_STRING_NOCRLF, out.data(), &out_len)) {
        return "";
    }
    std::string clean;
    clean.reserve(out_len);
    for (DWORD i = 0; i < out_len; ++i) {
        char c = out[i];
        if (c != '\0' && c != '\r' && c != '\n') {
            clean.push_back(c);
        }
    }
    return clean;
}

bool b64_decode(const std::string& input, std::vector<BYTE>& out) {
    if (input.empty()) return false;
    DWORD out_len = 0;
    if (!CryptStringToBinaryA(input.c_str(), static_cast<DWORD>(input.size()), CRYPT_STRING_BASE64, nullptr, &out_len, nullptr, nullptr)) {
        return false;
    }
    out.resize(out_len);
    if (!CryptStringToBinaryA(input.c_str(), static_cast<DWORD>(input.size()), CRYPT_STRING_BASE64, out.data(), &out_len, nullptr, nullptr)) {
        return false;
    }
    out.resize(out_len);
    return true;
}

std::string dpapi_encrypt(const std::string& plaintext) {
    DATA_BLOB blob_in{};
    blob_in.cbData = static_cast<DWORD>(plaintext.size());
    blob_in.pbData = reinterpret_cast<BYTE*>(const_cast<char*>(plaintext.data()));

    DATA_BLOB salt_blob{};
    salt_blob.cbData = static_cast<DWORD>(ENTROPY_SALT.size());
    salt_blob.pbData = reinterpret_cast<BYTE*>(const_cast<char*>(ENTROPY_SALT.data()));

    DATA_BLOB blob_out{};
    if (CryptProtectData(&blob_in, L"cm_creds", &salt_blob, nullptr, nullptr, CRYPTPROTECT_UI_FORBIDDEN, &blob_out)) {
        std::string b64 = b64_encode(blob_out.pbData, blob_out.cbData);
        LocalFree(blob_out.pbData);
        if (!b64.empty()) {
            return MAGIC_HEADER + b64;
        }
    }
    return MAGIC_HEADER + b64_encode(reinterpret_cast<const BYTE*>(plaintext.data()), static_cast<DWORD>(plaintext.size()));
}

std::string dpapi_decrypt(const std::string& ciphertext) {
    if (ciphertext.size() < MAGIC_HEADER.size() ||
        ciphertext.compare(0, MAGIC_HEADER.size(), MAGIC_HEADER) != 0) {
        return ciphertext;
    }
    std::string encoded = ciphertext.substr(MAGIC_HEADER.size());
    while (!encoded.empty() && (encoded.back() == '\r' || encoded.back() == '\n' || encoded.back() == ' ')) {
        encoded.pop_back();
    }
    std::vector<BYTE> raw;
    if (!b64_decode(encoded, raw) || raw.empty()) {
        return "";
    }
    DATA_BLOB blob_in{};
    blob_in.cbData = static_cast<DWORD>(raw.size());
    blob_in.pbData = raw.data();

    DATA_BLOB salt_blob{};
    salt_blob.cbData = static_cast<DWORD>(ENTROPY_SALT.size());
    salt_blob.pbData = reinterpret_cast<BYTE*>(const_cast<char*>(ENTROPY_SALT.data()));

    DATA_BLOB blob_out{};
    if (CryptUnprotectData(&blob_in, nullptr, &salt_blob, nullptr, nullptr, CRYPTPROTECT_UI_FORBIDDEN, &blob_out)) {
        std::string result(reinterpret_cast<const char*>(blob_out.pbData), blob_out.cbData);
        LocalFree(blob_out.pbData);
        return result;
    }
    return std::string(reinterpret_cast<const char*>(raw.data()), raw.size());
}

std::filesystem::path appdata_dir() {
    char exe_path[MAX_PATH]{};
    DWORD len = GetModuleFileNameA(nullptr, exe_path, MAX_PATH);
    if (len > 0) {
        std::filesystem::path exe_dir = std::filesystem::path(exe_path).parent_path();
        std::vector<std::filesystem::path> hint_paths = {
            exe_dir / "data_dir.txt",
            exe_dir.parent_path() / "data_dir.txt",
        };
        for (const auto& p : hint_paths) {
            std::ifstream hint(p);
            if (!hint) {
                continue;
            }
            std::string line;
            std::getline(hint, line);
            while (!line.empty() && (line.back() == '\r' || line.back() == '\n')) {
                line.pop_back();
            }
            if (!line.empty()) {
                std::filesystem::create_directories(line);
                return std::filesystem::path(line);
            }
        }
    }

    const char* appdata = std::getenv("APPDATA");
    if (!appdata) return std::filesystem::current_path();
    std::filesystem::path dir = std::filesystem::path(appdata) / "Cheating Mommy";
    std::filesystem::create_directories(dir);
    return dir;
}

std::string appdata_path() {
    return (appdata_dir() / "credentials.mommyfile").string();
}

std::string legacy_creds_path() {
    return (appdata_dir() / "credentials.txt").string();
}

void save_kv(const std::string& path, const std::unordered_map<std::string, std::string>& kv) {
    std::ostringstream out;
    const std::vector<std::string> ordered_keys = {
        "SERVER_URL",
        "LLM",
        "MODEL",
        "ACCESS_KEY",
        "API_KEY",
        "DEEPSEEK_API_KEY",
        "GEMINI_API_KEY"
    };

    std::unordered_map<std::string, bool> written;
    for (const auto& key : ordered_keys) {
        auto it = kv.find(key);
        if (it != kv.end()) {
            out << key << "=" << it->second << "\n";
        } else {
            out << key << "=\n";
        }
        written[key] = true;
    }

    for (const auto& pair : kv) {
        if (!written[pair.first]) {
            out << pair.first << "=" << pair.second << "\n";
        }
    }

    std::ofstream file_out(path, std::ios::binary | std::ios::trunc);
    if (file_out) {
        file_out << dpapi_encrypt(out.str());
    }
}

std::unordered_map<std::string, std::string> load_kv(const std::string& path) {
    std::unordered_map<std::string, std::string> kv;
    std::string legacy = legacy_creds_path();
    std::string source_path;
    if (std::filesystem::exists(path)) {
        source_path = path;
    } else if (std::filesystem::exists(legacy)) {
        source_path = legacy;
    } else {
        return kv;
    }

    std::ifstream in(source_path, std::ios::binary);
    if (!in) return kv;
    std::string content((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    in.close();

    std::string decrypted = dpapi_decrypt(content);
    std::istringstream iss(decrypted);
    std::string line;
    while (std::getline(iss, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        auto pos = line.find('=');
        if (pos == std::string::npos) continue;
        std::string key = line.substr(0, pos);
        std::string val = line.substr(pos + 1);
        kv[key] = val;
    }

    bool needs_upgrade = (source_path == legacy) ||
                         (!content.empty() && content.compare(0, MAGIC_HEADER.size(), MAGIC_HEADER) != 0);
    if (needs_upgrade) {
        save_kv(path, kv);
        if (source_path == legacy) {
            std::error_code ec;
            std::filesystem::remove(legacy, ec);
        }
    }
    return kv;
}

std::string trim_copy(const std::string& s) {
    size_t start = 0;
    while (start < s.size() && (s[start] == ' ' || s[start] == '\t' || s[start] == '\r' || s[start] == '\n')) {
        start++;
    }
    size_t end = s.size();
    while (end > start && (s[end - 1] == ' ' || s[end - 1] == '\t' || s[end - 1] == '\r' || s[end - 1] == '\n')) {
        end--;
    }
    std::string out = s.substr(start, end - start);
    if (out.size() >= 2 && out.front() == '"' && out.back() == '"') {
        out = out.substr(1, out.size() - 2);
    }
    return out;
}

std::string to_lower_copy(std::string s) {
    for (char& c : s) {
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    }
    return s;
}

std::string sha256_hex(const std::string& input) {
    HCRYPTPROV hProv = 0;
    HCRYPTHASH hHash = 0;
    if (!CryptAcquireContextA(&hProv, nullptr, nullptr, PROV_RSA_AES, CRYPT_VERIFYCONTEXT)) {
        return "";
    }
    if (!CryptCreateHash(hProv, CALG_SHA_256, 0, 0, &hHash)) {
        CryptReleaseContext(hProv, 0);
        return "";
    }
    if (!input.empty() &&
        !CryptHashData(hHash, reinterpret_cast<const BYTE*>(input.data()), static_cast<DWORD>(input.size()), 0)) {
        CryptDestroyHash(hHash);
        CryptReleaseContext(hProv, 0);
        return "";
    }
    BYTE hash_bytes[32]{};
    DWORD hash_len = sizeof(hash_bytes);
    std::string hex_out;
    if (CryptGetHashParam(hHash, HP_HASHVAL, hash_bytes, &hash_len, 0)) {
        static const char digits[] = "0123456789abcdef";
        hex_out.reserve(hash_len * 2);
        for (DWORD i = 0; i < hash_len; ++i) {
            hex_out.push_back(digits[(hash_bytes[i] >> 4) & 0x0F]);
            hex_out.push_back(digits[hash_bytes[i] & 0x0F]);
        }
    }
    CryptDestroyHash(hHash);
    CryptReleaseContext(hProv, 0);
    return hex_out;
}

bool is_custom_remote_server(const std::unordered_map<std::string, std::string>& kv) {
    auto it_url = kv.find("SERVER_URL");
    if (it_url == kv.end()) {
        return false;
    }
    std::string cleaned = to_lower_copy(trim_copy(it_url->second));
    return !cleaned.empty() && cleaned != "local";
}

bool is_local_unlocked(const std::unordered_map<std::string, std::string>& kv) {
    const std::string baked = to_lower_copy(trim_copy(EFFECTIVE_BAKED_HASH));
    if (baked.empty()) {
        return false;
    }
    auto it_url = kv.find("SERVER_URL");
    auto it_key = kv.find("ACCESS_KEY");
    if (it_url == kv.end() || it_key == kv.end()) {
        return false;
    }
    if (to_lower_copy(trim_copy(it_url->second)) != "local") {
        return false;
    }
    std::string access_key = trim_copy(it_key->second);
    if (access_key.empty()) {
        return false;
    }
    return sha256_hex(access_key) == baked;
}

std::string format_display_val(const std::string& key, const std::string& val) {
    if (val.empty()) return "(not set)";
    if (key == "SERVER_URL" || key == "LLM" || key == "MODEL") {
        return val;
    }
    if (val.length() <= 8) return "********";
    return val.substr(0, 4) + "..." + val.substr(val.length() - 4);
}

int main() {
    if (IsDebuggerPresent()) return 1;
    SetConsoleOutputCP(CP_UTF8);
    SetConsoleCP(CP_UTF8);
    std::string path = appdata_path();
    auto kv = load_kv(path);

    const std::vector<std::string> all_keys = {
        "SERVER_URL",
        "ACCESS_KEY",
        "LLM",
        "MODEL",
        "DEEPSEEK_API_KEY",
        "GEMINI_API_KEY",
        "API_KEY"
    };
    const std::vector<std::string> local_keys = {
        "SERVER_URL",
        "ACCESS_KEY",
        "LLM",
        "MODEL",
        "DEEPSEEK_API_KEY",
        "GEMINI_API_KEY"
    };
    const std::vector<std::string> custom_remote_keys = {
        "SERVER_URL",
        "ACCESS_KEY",
        "API_KEY"
    };
    const std::vector<std::string> public_keys = {
        "SERVER_URL",
        "ACCESS_KEY"
    };

    for (const auto& k : all_keys) {
        if (kv.find(k) == kv.end()) {
            kv[k] = "";
        }
    }

    while (true) {
        const auto& keys = is_local_unlocked(kv)
            ? local_keys
            : (is_custom_remote_server(kv) ? custom_remote_keys : public_keys);

        std::cout << "\n============================================\n";
        std::cout << "          Update Credentials\n";
        std::cout << "============================================\n";
        for (size_t i = 0; i < keys.size(); ++i) {
            const auto& k = keys[i];
            std::cout << " " << (i + 1) << ") " << k;
            int spaces = 18 - static_cast<int>(k.length());
            if (spaces < 1) spaces = 1;
            std::cout << std::string(spaces, ' ') << ": [" << format_display_val(k, kv[k]) << "]\n";
        }
        std::cout << " " << (keys.size() + 1) << ") Exit\n";
        std::cout << "Choose [1-" << (keys.size() + 1) << "]: ";

        int choice = 0;
        if (!(std::cin >> choice)) return 0;
        std::cin.ignore(std::numeric_limits<std::streamsize>::max(), '\n');

        if (choice == static_cast<int>(keys.size() + 1)) {
            break;
        }

        if (choice < 1 || choice > static_cast<int>(keys.size())) {
            std::cout << "Invalid choice. Please try again.\n";
            continue;
        }

        std::string selected_key = keys[choice - 1];
        if (selected_key == "SERVER_URL") {
            std::cout << "\nEnter new value for SERVER_URL (leave empty for default server): ";
        } else if (selected_key == "LLM") {
            std::cout << "\nEnter LLM ('deepseek' or 'gemini'): ";
        } else if (selected_key == "MODEL") {
            std::cout << "\nEnter MODEL (e.g. 'deepseek-flash', 'gemini-2.5-flash', or empty for default): ";
        } else {
            std::cout << "\nEnter new value for " << selected_key << " (leave empty to clear): ";
        }
        std::string value;
        std::getline(std::cin, value);

        kv[selected_key] = value;
        save_kv(path, kv);
        std::cout << ">> Successfully saved " << selected_key << "!\n";
    }

    return 0;
}
