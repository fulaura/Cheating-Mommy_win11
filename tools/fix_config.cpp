#include <windows.h>
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <utility>
#include <filesystem>
#include <cctype>

namespace fs = std::filesystem;

enum class JsonType {
    Null,
    Bool,
    Number,
    String,
    Array,
    Object
};

struct JsonValue {
    JsonType type = JsonType::Null;
    bool bool_val = false;
    std::string raw_num = "0";
    std::string str_val;
    std::vector<JsonValue> arr_val;
    std::vector<std::pair<std::string, JsonValue>> obj_val;

    static JsonValue make_null() {
        JsonValue v;
        v.type = JsonType::Null;
        return v;
    }
    static JsonValue make_bool(bool b) {
        JsonValue v;
        v.type = JsonType::Bool;
        v.bool_val = b;
        return v;
    }
    static JsonValue make_number(const std::string& raw) {
        JsonValue v;
        v.type = JsonType::Number;
        v.raw_num = raw;
        return v;
    }
    static JsonValue make_string(const std::string& s) {
        JsonValue v;
        v.type = JsonType::String;
        v.str_val = s;
        return v;
    }
    static JsonValue make_array(const std::vector<JsonValue>& a = {}) {
        JsonValue v;
        v.type = JsonType::Array;
        v.arr_val = a;
        return v;
    }
    static JsonValue make_object(const std::vector<std::pair<std::string, JsonValue>>& o = {}) {
        JsonValue v;
        v.type = JsonType::Object;
        v.obj_val = o;
        return v;
    }

    bool has_key(const std::string& key) const {
        if (type != JsonType::Object) return false;
        for (const auto& kv : obj_val) {
            if (kv.first == key) return true;
        }
        return false;
    }

    JsonValue* get_key(const std::string& key) {
        if (type != JsonType::Object) return nullptr;
        for (auto& kv : obj_val) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }

    const JsonValue* get_key(const std::string& key) const {
        if (type != JsonType::Object) return nullptr;
        for (const auto& kv : obj_val) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }
};

void skip_whitespace_and_comments(const std::string& src, size_t& pos) {
    while (pos < src.size()) {
        char c = src[pos];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
            pos++;
            continue;
        }
        // Single-line comment: // or #
        if (c == '#' || (c == '/' && pos + 1 < src.size() && src[pos + 1] == '/')) {
            while (pos < src.size() && src[pos] != '\n') {
                pos++;
            }
            continue;
        }
        // Multi-line comment: /* ... */
        if (c == '/' && pos + 1 < src.size() && src[pos + 1] == '*') {
            pos += 2;
            while (pos + 1 < src.size() && !(src[pos] == '*' && src[pos + 1] == '/')) {
                pos++;
            }
            if (pos + 1 < src.size()) pos += 2;
            continue;
        }
        break;
    }
}

bool parse_string(const std::string& src, size_t& pos, std::string& out) {
    if (pos >= src.size() || src[pos] != '"') return false;
    pos++; // skip opening quote
    out.clear();

    while (pos < src.size()) {
        char c = src[pos++];
        if (c == '"') {
            return true;
        }
        if (c == '\\') {
            if (pos >= src.size()) return false;
            char esc = src[pos++];
            switch (esc) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    // 4 hex digits
                    if (pos + 4 <= src.size()) {
                        out += "\\u" + src.substr(pos, 4);
                        pos += 4;
                    }
                    break;
                }
                default:
                    out += esc;
                    break;
            }
        } else {
            out += c;
        }
    }
    return false;
}

bool parse_number(const std::string& src, size_t& pos, std::string& out) {
    size_t start = pos;
    if (pos < src.size() && src[pos] == '-') {
        pos++;
    }
    bool has_digits = false;
    while (pos < src.size() && std::isdigit(static_cast<unsigned char>(src[pos]))) {
        pos++;
        has_digits = true;
    }
    if (!has_digits) return false;

    if (pos < src.size() && src[pos] == '.') {
        pos++;
        while (pos < src.size() && std::isdigit(static_cast<unsigned char>(src[pos]))) {
            pos++;
        }
    }

    if (pos < src.size() && (src[pos] == 'e' || src[pos] == 'E')) {
        pos++;
        if (pos < src.size() && (src[pos] == '+' || src[pos] == '-')) {
            pos++;
        }
        while (pos < src.size() && std::isdigit(static_cast<unsigned char>(src[pos]))) {
            pos++;
        }
    }

    out = src.substr(start, pos - start);
    return true;
}

bool parse_json_value(const std::string& src, size_t& pos, JsonValue& val);

bool parse_array(const std::string& src, size_t& pos, JsonValue& val) {
    if (pos >= src.size() || src[pos] != '[') return false;
    pos++; // skip '['
    val.type = JsonType::Array;
    val.arr_val.clear();

    skip_whitespace_and_comments(src, pos);
    if (pos < src.size() && src[pos] == ']') {
        pos++;
        return true;
    }

    while (pos < src.size()) {
        JsonValue item;
        if (!parse_json_value(src, pos, item)) return false;
        val.arr_val.push_back(item);

        skip_whitespace_and_comments(src, pos);
        if (pos < src.size() && src[pos] == ',') {
            pos++;
            skip_whitespace_and_comments(src, pos);
        } else if (pos < src.size() && src[pos] == ']') {
            pos++;
            return true;
        } else {
            return false;
        }
    }
    return false;
}

bool parse_object(const std::string& src, size_t& pos, JsonValue& val) {
    if (pos >= src.size() || src[pos] != '{') return false;
    pos++; // skip '{'
    val.type = JsonType::Object;
    val.obj_val.clear();

    skip_whitespace_and_comments(src, pos);
    if (pos < src.size() && src[pos] == '}') {
        pos++;
        return true;
    }

    while (pos < src.size()) {
        skip_whitespace_and_comments(src, pos);
        std::string key;
        if (!parse_string(src, pos, key)) return false;

        skip_whitespace_and_comments(src, pos);
        if (pos >= src.size() || src[pos] != ':') return false;
        pos++; // skip ':'

        JsonValue child_val;
        if (!parse_json_value(src, pos, child_val)) return false;
        val.obj_val.push_back({key, child_val});

        skip_whitespace_and_comments(src, pos);
        if (pos < src.size() && src[pos] == ',') {
            pos++;
            skip_whitespace_and_comments(src, pos);
        } else if (pos < src.size() && src[pos] == '}') {
            pos++;
            return true;
        } else {
            return false;
        }
    }
    return false;
}

bool parse_json_value(const std::string& src, size_t& pos, JsonValue& val) {
    skip_whitespace_and_comments(src, pos);
    if (pos >= src.size()) return false;

    char c = src[pos];
    if (c == '{') {
        return parse_object(src, pos, val);
    }
    if (c == '[') {
        return parse_array(src, pos, val);
    }
    if (c == '"') {
        std::string s;
        if (!parse_string(src, pos, s)) return false;
        val = JsonValue::make_string(s);
        return true;
    }
    if (c == 't' && src.compare(pos, 4, "true") == 0) {
        pos += 4;
        val = JsonValue::make_bool(true);
        return true;
    }
    if (c == 'f' && src.compare(pos, 5, "false") == 0) {
        pos += 5;
        val = JsonValue::make_bool(false);
        return true;
    }
    if (c == 'n' && src.compare(pos, 4, "null") == 0) {
        pos += 4;
        val = JsonValue::make_null();
        return true;
    }
    if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
        std::string num_str;
        if (!parse_number(src, pos, num_str)) return false;
        val = JsonValue::make_number(num_str);
        return true;
    }

    return false;
}

std::string escape_string(const std::string& s) {
    std::string res = "\"";
    for (char c : s) {
        if (c == '"') res += "\\\"";
        else if (c == '\\') res += "\\\\";
        else if (c == '\b') res += "\\b";
        else if (c == '\f') res += "\\f";
        else if (c == '\n') res += "\\n";
        else if (c == '\r') res += "\\r";
        else if (c == '\t') res += "\\t";
        else res += c;
    }
    res += "\"";
    return res;
}

std::string serialize_json(const JsonValue& val, int indent_level = 0, int indent_size = 2) {
    std::string indent(indent_level * indent_size, ' ');
    std::string child_indent((indent_level + 1) * indent_size, ' ');

    switch (val.type) {
        case JsonType::Null: return "null";
        case JsonType::Bool: return val.bool_val ? "true" : "false";
        case JsonType::Number: return val.raw_num;
        case JsonType::String: return escape_string(val.str_val);
        case JsonType::Array: {
            if (val.arr_val.empty()) return "[]";
            std::string res = "[\n";
            for (size_t i = 0; i < val.arr_val.size(); ++i) {
                res += child_indent + serialize_json(val.arr_val[i], indent_level + 1, indent_size);
                if (i + 1 < val.arr_val.size()) res += ",";
                res += "\n";
            }
            res += indent + "]";
            return res;
        }
        case JsonType::Object: {
            if (val.obj_val.empty()) return "{}";
            std::string res = "{\n";
            for (size_t i = 0; i < val.obj_val.size(); ++i) {
                res += child_indent + escape_string(val.obj_val[i].first) + ": " +
                       serialize_json(val.obj_val[i].second, indent_level + 1, indent_size);
                if (i + 1 < val.obj_val.size()) res += ",";
                res += "\n";
            }
            res += indent + "}";
            return res;
        }
    }
    return "null";
}

JsonValue get_default_config() {
    using JV = JsonValue;

    // mouse
    std::vector<std::pair<std::string, JV>> mouse_obj = {
        {"smooth", JV::make_bool(true)},
        {"duration", JV::make_array({JV::make_number("0.18"), JV::make_number("0.25")})},
        {"steps", JV::make_array({JV::make_number("20"), JV::make_number("80")})},
        {"curve_strength", JV::make_array({JV::make_number("20"), JV::make_number("80")})},
        {"speed", JV::make_number("0")},
        {"path_mode", JV::make_string("indirect")},
        {"jitter", JV::make_array({JV::make_number("0"), JV::make_number("5")})}
    };

    // ocr
    std::vector<std::pair<std::string, JV>> ocr_obj = {
        {"lang", JV::make_string("rus+eng")},
        {"config", JV::make_string("")},
        {"mode", JV::make_string("chunk")},
        {"x_thresh", JV::make_number("20")},
        {"y_thresh", JV::make_number("4")},
        {"group_y_thresh", JV::make_number("35")},
        {"crop_bbox", JV::make_array({})},
        {"crop_clamp", JV::make_bool(true)}
    };

    // hotkeys
    std::vector<std::pair<std::string, JV>> hotkeys_obj = {
        {"toggle_commands", JV::make_string("l")},
        {"window_visibility", JV::make_string("k")},
        {"turned_on_by_default", JV::make_bool(true)},
        {"visible_by_default", JV::make_bool(false)},
        {"answer_key", JV::make_string("p")},
        {"copy_key", JV::make_string("o")},
        {"info_key", JV::make_string("i")},
        {"context_key", JV::make_string(";")}
    };

    // ui.logs
    std::vector<std::pair<std::string, JV>> logs_obj = {
        {"history_max", JV::make_number("10")},
        {"size", JV::make_number("11")},
        {"text_color", JV::make_string("#000000")},
        {"action_log", JV::make_bool(true)},
        {"input", JV::make_bool(true)}
    };

    // ui.hint
    std::vector<std::pair<std::string, JV>> hint_obj = {
        {"visible", JV::make_bool(true)},
        {"color", JV::make_string("#111111")},
        {"size", JV::make_number("6")}
    };

    // ui.context_window
    std::vector<std::pair<std::string, JV>> context_win_obj = {
        {"rectangle_opacity", JV::make_number("0.35")},
        {"rectangle_thickness", JV::make_number("1")},
        {"button_size", JV::make_number("9")},
        {"button_opacity", JV::make_number("0.8")}
    };

    // ui
    std::vector<std::pair<std::string, JV>> ui_obj = {
        {"window_pos", JV::make_string("mouse-(200, -160)")},
        {"window_size", JV::make_array({JV::make_number("420"), JV::make_number("260")})},
        {"transparency", JV::make_number("1.0")},
        {"background_color", JV::make_string("#ffffff")},
        {"border_color", JV::make_string("#ffffff")},
        {"border_thickness", JV::make_number("2")},
        {"header_visible", JV::make_bool(false)},
        {"logs", JV::make_object(logs_obj)},
        {"hint", JV::make_object(hint_obj)},
        {"context_window", JV::make_object(context_win_obj)}
    };

    // device
    std::vector<std::pair<std::string, JV>> device_obj = {
        {"active", JV::make_bool(true)},
        {"save_photo", JV::make_bool(true)},
        {"save_dir", JV::make_string("device/captures")},
        {"save_session_log", JV::make_string("device/logs")},
        {"device_context", JV::make_string("")}
    };

    // root
    std::vector<std::pair<std::string, JV>> root_obj = {
        {"mouse", JV::make_object(mouse_obj)},
        {"ocr", JV::make_object(ocr_obj)},
        {"hotkeys", JV::make_object(hotkeys_obj)},
        {"ui", JV::make_object(ui_obj)},
        {"device", JV::make_object(device_obj)}
    };

    return JV::make_object(root_obj);
}

void merge_and_fix(const JsonValue& def_val, JsonValue& cur_val, const std::string& path_prefix, std::vector<std::string>& added_params) {
    if (def_val.type != JsonType::Object || cur_val.type != JsonType::Object) {
        return;
    }

    for (const auto& def_pair : def_val.obj_val) {
        const std::string& key = def_pair.first;
        const JsonValue& def_child = def_pair.second;
        std::string current_path = path_prefix.empty() ? key : (path_prefix + "." + key);

        JsonValue* cur_child = cur_val.get_key(key);
        if (!cur_child) {
            // Missing parameter or section!
            cur_val.obj_val.push_back({key, def_child});
            std::string desc = current_path;
            if (def_child.type == JsonType::Object) {
                desc += " (section added with all defaults)";
            } else {
                desc += " (added default: " + serialize_json(def_child) + ")";
            }
            added_params.push_back(desc);
        } else {
            // Parameter exists. If both are objects, recursively check for missing children.
            if (def_child.type == JsonType::Object && cur_child->type == JsonType::Object) {
                merge_and_fix(def_child, *cur_child, current_path, added_params);
            }
            // Existing value is kept untouched!
        }
    }
}

std::string find_config_path(int argc, char* argv[]) {
    // 1. Argument if specified
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (!arg.empty() && arg[0] != '-') {
            return arg;
        }
    }

    char exe_path[MAX_PATH]{};
    DWORD len = GetModuleFileNameA(nullptr, exe_path, MAX_PATH);
    if (len > 0) {
        fs::path exe_dir = fs::path(exe_path).parent_path();
        // 2. Next to executable
        if (fs::exists(exe_dir / "config.json")) {
            return (exe_dir / "config.json").string();
        }
        // 3. Parent directory of executable (e.g. {app}\tools\ -> {app}\config.json)
        if (fs::exists(exe_dir.parent_path() / "config.json")) {
            return (exe_dir.parent_path() / "config.json").string();
        }
    }

    // 4. Current working directory
    if (fs::exists("config.json")) {
        return "config.json";
    }

    // 5. In Program Files install directory
    const char* program_files = std::getenv("ProgramFiles(x86)");
    if (!program_files) program_files = std::getenv("ProgramFiles");
    if (program_files) {
        fs::path pf_cfg = fs::path(program_files) / "Cheating Mommy" / "config.json";
        if (fs::exists(pf_cfg)) {
            return pf_cfg.string();
        }
    }

    // 6. Default target path if creating fresh file
    if (len > 0) {
        fs::path exe_dir = fs::path(exe_path).parent_path();
        if (exe_dir.filename() == "tools") {
            return (exe_dir.parent_path() / "config.json").string();
        }
        return (exe_dir / "config.json").string();
    }
    return "config.json";
}

bool read_file_content(const std::string& path, std::string& content) {
    std::ifstream in(path, std::ios::in | std::ios::binary);
    if (!in) return false;
    std::ostringstream ss;
    ss << in.rdbuf();
    content = ss.str();
    return true;
}

bool write_file_content(const std::string& path, const std::string& content) {
    std::ofstream out(path, std::ios::out | std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out << content;
    return true;
}

bool is_launched_from_explorer() {
    DWORD proc_list[2]{};
    DWORD count = GetConsoleProcessList(proc_list, 2);
    return count <= 1;
}

int main(int argc, char* argv[]) {
    if (IsDebuggerPresent()) return 1;
    SetConsoleOutputCP(CP_UTF8);
    SetConsoleCP(CP_UTF8);

    bool quiet_mode = false;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "-q" || arg == "--quiet" || arg == "-s" || arg == "--silent") {
            quiet_mode = true;
        }
    }

    std::cout << "=========================================================\n";
    std::cout << "        Cheating Mommy - Config Validator & Fixer        \n";
    std::cout << "=========================================================\n\n";

    std::string config_path = find_config_path(argc, argv);
    std::cout << "[i] Target config file: " << config_path << "\n\n";

    JsonValue default_cfg = get_default_config();
    std::string raw_content;
    bool file_exists = read_file_content(config_path, raw_content);

    if (!file_exists) {
        std::cout << "[!] config.json was not found at specified path.\n";
        std::cout << "[*] Creating new config.json with all default parameters...\n";
        std::string serialized = serialize_json(default_cfg, 0, 2);
        if (write_file_content(config_path, serialized)) {
            std::cout << "\n[OK] Successfully created fresh " << config_path << "!\n";
        } else {
            std::cerr << "\n[ERROR] Failed to create " << config_path << " (check write permissions).\n";
            if (is_launched_from_explorer() && !quiet_mode) {
                std::cout << "\nPress Enter to exit...";
                std::cin.get();
            }
            return 1;
        }
    } else {
        size_t parse_pos = 0;
        JsonValue user_cfg;
        if (!parse_json_value(raw_content, parse_pos, user_cfg) || user_cfg.type != JsonType::Object) {
            std::cerr << "[ERROR] Could not parse existing config.json as a valid JSON object!\n";
            std::cerr << "        Please verify your config syntax before running fix_config.\n";
            if (is_launched_from_explorer() && !quiet_mode) {
                std::cout << "\nPress Enter to exit...";
                std::cin.get();
            }
            return 1;
        }

        std::cout << "[*] Scanning for missing parameters...\n";
        std::vector<std::string> added_params;
        merge_and_fix(default_cfg, user_cfg, "", added_params);

        if (added_params.empty()) {
            std::cout << "\n[OK] All configuration parameters are already present.\n";
            std::cout << "     No missing parameters found in config.json.\n";
        } else {
            std::cout << "\nFound " << added_params.size() << " missing parameter(s):\n";
            for (const auto& item : added_params) {
                std::cout << "  [+] " << item << "\n";
            }

            std::string updated_json = serialize_json(user_cfg, 0, 2);
            if (write_file_content(config_path, updated_json)) {
                std::cout << "\n[OK] Successfully added " << added_params.size()
                          << " missing parameter(s) to " << config_path << "!\n";
                std::cout << "     All existing settings were preserved.\n";
            } else {
                std::cerr << "\n[ERROR] Failed to save updated config to " << config_path
                          << " (check write permissions).\n";
                if (is_launched_from_explorer() && !quiet_mode) {
                    std::cout << "\nPress Enter to exit...";
                    std::cin.get();
                }
                return 1;
            }
        }
    }

    std::cout << "=========================================================\n";

    if (is_launched_from_explorer() && !quiet_mode) {
        std::cout << "\nPress Enter to exit...";
        std::cin.get();
    }

    return 0;
}
